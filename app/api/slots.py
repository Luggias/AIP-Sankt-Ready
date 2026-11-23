"""Time slots: publish, list, delete (FR-4), and the open slots of others (until search, E).

Rules for publishing [assumption, CS 1]: the start lies in the future (also just before:
people may meet in person or only need the link) and at most 90 days ahead, on a quarter
hour; the duration is one of SLOT_DURATIONS; a slot must not clash with the student's own
slots or with sessions they booked; at most 30 open slots per student.

Concurrency: publishing and booking first lock the student's own row (`lock_student`), so two
requests of the same person (a double click) run one after the other and the clash check
sees the first result. Booking and deleting lock the slot row, so a slot cannot be deleted
while someone books it.
"""

from datetime import datetime, timedelta

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import and_, func, select

from app.auth import CurrentUser
from app.db import DbSession, utcnow
from app.models import Booking, BookingStatus, Profile, Slot, User
from app.schemas import SLOT_DURATIONS, OpenSlotOut, PersonOut, SlotIn, SlotOut
from app.services import rules

router = APIRouter(tags=["slots"])

INVALID = status.HTTP_422_UNPROCESSABLE_CONTENT
CONFLICT = status.HTTP_409_CONFLICT

MAX_AHEAD = timedelta(days=90)
LONGEST = timedelta(minutes=max(SLOT_DURATIONS))
MAX_OPEN_SLOTS = 30


def person(profile: Profile) -> PersonOut:
    return PersonOut(
        id=profile.student_id,
        name=profile.name,
        programme=profile.programme,
        tracks=profile.tracks,
        formats=profile.formats,
        languages=profile.languages,
        target_firms=profile.target_firms,
    )


def _end(slot: Slot) -> datetime:
    return slot.start + timedelta(minutes=slot.duration_minutes)


def _active_booking(slot_id: int):
    return and_(Booking.slot_id == slot_id, Booking.status == BookingStatus.ACTIVE)


def lock_student(db, student_id: int) -> None:
    """Serialise the actions of one student (Postgres; SQLite has no row locks)."""
    db.execute(select(User.id).where(User.id == student_id).with_for_update())


def clash(db, student_id: int, start: datetime, end: datetime) -> str | None:
    """Why [start, end) does not fit the student's calendar, or None (review of PR #5): their
    own slots, booked or not, and the sessions they booked with others."""
    near = and_(Slot.start < end, Slot.start > start - LONGEST, Slot.deleted_at.is_(None))
    for own in db.scalars(select(Slot).where(Slot.owner_id == student_id, near)):
        if _end(own) > start:
            return "This overlaps with one of your slots."
    for booked in db.scalars(
        select(Slot)
        .join(Booking, Booking.slot_id == Slot.id)
        .where(
            Booking.booker_id == student_id,
            Booking.status == BookingStatus.ACTIVE,
            near,
        )
    ):
        if _end(booked) > start:
            return "You have booked another session at this time."
    return None


@router.get("/slots/mine")
def my_slots(user: CurrentUser, db: DbSession) -> list[SlotOut]:
    """FR-4: one's own slots that have not ended yet, with who booked them."""
    now = utcnow()
    rows = db.execute(
        select(Slot, Booking, Profile)
        .outerjoin(Booking, _active_booking(Slot.id))
        .outerjoin(Profile, Profile.student_id == Booking.booker_id)
        .where(
            Slot.owner_id == user.id,
            Slot.deleted_at.is_(None),
            # Only slots that may not have ended yet; the exact end is checked below (review CS 2).
            Slot.start > now - LONGEST,
        )
        .order_by(Slot.start)
    ).all()
    return [
        SlotOut(
            id=slot.id,
            start=slot.start,
            duration_minutes=slot.duration_minutes,
            online=slot.online,
            booked=booking is not None,
            booked_by=person(profile) if profile else None,
        )
        for slot, booking, profile in rows
        if _end(slot) > now
    ]


@router.post("/slots", status_code=status.HTTP_201_CREATED)
def publish_slot(body: SlotIn, user: CurrentUser, db: DbSession) -> SlotOut:
    """FR-4: publish a slot others can book."""
    now = utcnow()
    start = body.start
    if start <= now:
        raise HTTPException(INVALID, "Choose a time in the future.")
    if start > now + MAX_AHEAD:
        raise HTTPException(INVALID, "Choose a time within the next 90 days.")
    if start.minute % 15 or start.second or start.microsecond:
        raise HTTPException(INVALID, "Choose a start on the quarter hour.")
    if user.id in rules.suspended_students(now):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You are suspended and cannot publish.")

    lock_student(db, user.id)
    open_slots = db.scalar(
        select(func.count(Slot.id)).where(
            Slot.owner_id == user.id, Slot.deleted_at.is_(None), Slot.start > now
        )
    )
    if open_slots >= MAX_OPEN_SLOTS:
        raise HTTPException(CONFLICT, f"You can have at most {MAX_OPEN_SLOTS} upcoming slots.")

    problem = clash(db, user.id, start, start + timedelta(minutes=body.duration_minutes))
    if problem:
        raise HTTPException(CONFLICT, problem)

    slot = Slot(
        owner_id=user.id, start=start, duration_minutes=body.duration_minutes, online=body.online
    )
    db.add(slot)
    db.commit()
    return SlotOut(
        id=slot.id,
        start=slot.start,
        duration_minutes=slot.duration_minutes,
        online=slot.online,
        booked=False,
    )


@router.delete("/slots/{slot_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_slot(slot_id: int, user: CurrentUser, db: DbSession) -> None:
    """FR-4: delete one's own slot while nobody has booked it. Soft delete (ADR-0003)."""
    slot = db.scalar(
        select(Slot).where(Slot.id == slot_id, Slot.deleted_at.is_(None)).with_for_update()
    )
    if slot is None or slot.owner_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Slot not found.")
    if db.scalar(select(Booking.id).where(_active_booking(slot.id))) is not None:
        raise HTTPException(CONFLICT, "This slot is booked. Cancel the booking instead.")
    slot.deleted_at = utcnow()
    db.commit()


@router.get("/slots/open")
def open_slots(user: CurrentUser, db: DbSession) -> list[OpenSlotOut]:
    """Free future slots of other students. Interim list until the search (FR-5, FR-6) with
    BWL 1's find_partners arrives in package E; suspended students are hidden (FR-29)."""
    now = utcnow()
    suspended = rules.suspended_students(now)
    rows = db.execute(
        select(Slot, Profile)
        .join(Profile, Profile.student_id == Slot.owner_id)
        .outerjoin(Booking, _active_booking(Slot.id))
        .where(
            Slot.deleted_at.is_(None),
            Slot.start > now,
            Slot.owner_id != user.id,
            Slot.owner_id.not_in(suspended),  # in the query, before the limit (review PR #5)
            Booking.id.is_(None),
        )
        .order_by(Slot.start)
        .limit(200)
    ).all()
    return [
        OpenSlotOut(
            id=slot.id,
            start=slot.start,
            duration_minutes=slot.duration_minutes,
            online=slot.online,
            owner=person(profile),
        )
        for slot, profile in rows
    ]

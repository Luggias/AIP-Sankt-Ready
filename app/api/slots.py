"""Time slots: publish, list, delete (FR-4). Others find them through the search (search.py).

Rules for publishing [CS 1, confirmed in Session 2]: the start lies in the future (also just
before: people may meet in person or only need the link) and at most 90 days ahead, on a quarter
hour; one format per slot with a duration that fits it (domain.types.DURATIONS); a slot must not
clash with the student's own slots or with sessions they booked; at most 30 open slots per
student. Since #49 (weekly of 2.12.2026) a slot is for one track of the student's profile and for
some of its languages (topic below); the search compares these instead of the profile.

Concurrency: publishing and booking first lock the student's own row (`lock_student`), so two
requests of the same person (a double click) run one after the other and the clash check
sees the first result. Booking and deleting lock the slot row, so a slot cannot be deleted
while someone books it.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import and_, func, select

from app.auth import CurrentUser
from app.db import DbSession, ReleasingRoute, utcnow
from app.models import Booking, BookingSetup, BookingStatus, Profile, Slot, User
from app.schemas import SLOT_DURATIONS, PersonCardOut, PersonOut, SlotIn, SlotOut
from app.services import accounts, busy, rules
from domain.types import Track

router = APIRouter(tags=["slots"], route_class=ReleasingRoute)

INVALID = status.HTTP_422_UNPROCESSABLE_CONTENT
CONFLICT = status.HTTP_409_CONFLICT

MAX_AHEAD = timedelta(days=90)
LONGEST = timedelta(minutes=max(SLOT_DURATIONS))
MAX_OPEN_SLOTS = 30


def person(
    profile: Profile | None,
    scores: dict[str, float] | None = None,
    count: int | None = None,
    *,
    student_id: int = 0,
) -> PersonOut:
    """``scores`` and ``count``: FR-15, from rules.public_scores where the page shows them. No
    profile: a deleted account (#52), in the partner's history as «Deleted account», without
    scores: the ratings it received are gone."""
    if profile is None:
        return PersonOut(
            id=student_id,
            name=accounts.DELETED_NAME,
            programme="",
            tracks=[],
            languages=[],
            target_firms=[],
            deleted=True,
        )
    return PersonOut(
        id=profile.student_id,
        name=profile.name,
        programme=profile.programme,
        level=profile.level,
        university=profile.university,
        tracks=profile.tracks,
        languages=profile.languages,
        target_firms=profile.target_firms,
        other_track=profile.other_track,
        scores=scores,
        ratings_count=count if scores else None,
    )


def card(
    profile: Profile | None,
    scores: dict[str, float] | None = None,
    count: int | None = None,
    *,
    student_id: int = 0,
) -> PersonCardOut:
    """#51: the card in the search (schemas.PersonCardOut); since the UI review of CS 2 also the
    partner of a session until it ended (``partner_out``), whose name opens the same card. No
    profile: a deleted account, with nothing on the card (``person``)."""
    if profile is None:
        return PersonCardOut(**person(None, student_id=student_id).model_dump(), semester=0)
    return PersonCardOut(
        **person(profile, scores, count).model_dump(),
        semester=profile.semester,
        gpa=profile.gpa,
        internships_tier1=profile.internships_tier1,
        internships_tier2=profile.internships_tier2,
        internships_tier3=profile.internships_tier3,
        linkedin_url=profile.linkedin_url,
    )


def partner_out(
    profile: Profile | None,
    scores: dict[str, float] | None = None,
    count: int | None = None,
    *,
    student_id: int = 0,
    ended: bool,
) -> PersonCardOut | PersonOut:
    """Review of #75 by CS 1 (decision 8.12.2026): the partner's card helps to prepare, so only
    while the session lies ahead; after it, and so when rating (FR-15 rates the session, not the
    CV), only what ``person`` shows."""
    if ended:
        return person(profile, scores, count, student_id=student_id)
    return card(profile, scores, count, student_id=student_id)


def topic(body: SlotIn, profile: Profile | None) -> tuple[Track, list[str]]:
    """#49: the track and languages of a new slot, checked against the profile, as the form
    offers them. Left out: the only track of the profile (the form preselects it) and all of its
    languages (the form selects them all)."""
    if profile is None:
        raise HTTPException(CONFLICT, "Create your profile first.")
    tracks = [Track(t) for t in profile.tracks]
    track = body.track
    if track is None:
        if len(tracks) != 1:
            raise HTTPException(INVALID, "Choose the track this slot is for.")
        track = tracks[0]
    if track not in tracks:
        raise HTTPException(INVALID, "Choose one of the tracks in your profile.")
    languages = profile.languages if body.languages is None else body.languages
    if not set(languages) <= set(profile.languages):
        raise HTTPException(INVALID, "Choose languages from your profile.")
    return track, list(languages)


def _end(slot: Slot) -> datetime:
    return slot.start + timedelta(minutes=slot.duration_minutes)


def _active_booking(slot_id: int):
    return and_(Booking.slot_id == slot_id, Booking.status == BookingStatus.ACTIVE)


def lock_student(db, student_id: int) -> None:
    """Serialise the actions of one student (Postgres; SQLite has no row locks). FOR NO KEY
    UPDATE, which two of these still wait for, but a foreign key check does not: a route that
    locks a booking and then adds a row naming the student (an agreement, a proposal, a join of
    the call, a rating) would otherwise wait for this lock while holding the booking, and
    accepting a new time, which holds both students and then locks the booking, for that route:
    a deadlock, and a 500 for one of the two (re-review of #62 by CS 2)."""
    db.execute(select(User.id).where(User.id == student_id).with_for_update(key_share=True))


@dataclass(frozen=True)
class Clash:
    """A time of the student's that [start, end) overlaps: one of their own slots, or a session
    they booked with someone else."""

    slot_id: int
    start: datetime
    end: datetime
    own: bool  # the student's own slot; False: a slot of someone else that they booked
    booking_id: int | None  # an active booking makes it a session; None: an open own slot

    @property
    def open(self) -> bool:
        """An own slot nobody booked: the student may give it up for another time."""
        return self.own and self.booking_id is None


def clashes(
    db, student_id: int, start: datetime, end: datetime, except_slot: int | None = None
) -> list[Clash]:
    """Everything of the student's that overlaps [start, end), earliest first (review of PR #5):
    their own slots, booked or not, and the sessions they booked with others. ``except_slot``:
    the slot of a session that moves (#54), which does not clash with itself, or an own slot
    given up for the booking (book, ``replace_slot_id``)."""
    near = and_(Slot.start < end, Slot.start > start - LONGEST, Slot.deleted_at.is_(None))
    if except_slot is not None:
        near = and_(near, Slot.id != except_slot)
    own = db.execute(
        select(Slot, Booking.id)
        .outerjoin(Booking, _active_booking(Slot.id))
        .where(Slot.owner_id == student_id, near)
    ).all()
    booked = db.execute(
        select(Slot, Booking.id)
        .join(Booking, Booking.slot_id == Slot.id)
        .where(Booking.booker_id == student_id, Booking.status == BookingStatus.ACTIVE, near)
    ).all()
    found = [
        Clash(slot.id, slot.start, _end(slot), is_own, booking_id)
        for rows, is_own in ((own, True), (booked, False))
        for slot, booking_id in rows
        if _end(slot) > start
    ]
    return sorted(found, key=lambda c: (c.start, c.slot_id))


def open_own_slot(db, student_id: int, slot_id: int, start: datetime, end: datetime) -> Slot | None:
    """The student's own slot ``slot_id``, locked, if nobody booked it and it overlaps [start,
    end): the one they give up when booking another student's slot at that time (book,
    ``replace_slot_id``). None if it is gone, booked or elsewhere in time."""
    slot = db.scalar(
        select(Slot)
        .where(Slot.id == slot_id, Slot.owner_id == student_id, Slot.deleted_at.is_(None))
        .with_for_update()
    )
    if slot is None or not (slot.start < end and start < _end(slot)):
        return None
    if db.scalar(select(Booking.id).where(_active_booking(slot.id))) is not None:
        return None
    return slot


def clash(
    db, student_id: int, start: datetime, end: datetime, except_slot: int | None = None
) -> str | None:
    """Why [start, end) does not fit the student's calendar, or None (``clashes``)."""
    found = clashes(db, student_id, start, end, except_slot)
    if any(c.own for c in found):
        return "This overlaps with one of your slots."
    if found:
        return "You have booked another session at this time."
    return None


@router.get("/slots/mine")
def my_slots(user: CurrentUser, db: DbSession) -> list[SlotOut]:
    """FR-4: one's own slots that have not ended yet, with who booked them."""
    now = utcnow()
    rows = db.execute(
        select(Slot, Booking, Profile, BookingSetup.online)
        .outerjoin(Booking, _active_booking(Slot.id))
        .outerjoin(Profile, Profile.student_id == Booking.booker_id)
        .outerjoin(BookingSetup, BookingSetup.booking_id == Booking.id)
        .where(
            Slot.owner_id == user.id,
            Slot.deleted_at.is_(None),
            # Only slots that may not have ended yet; the exact end is checked below (review CS 2).
            Slot.start > now - LONGEST,
        )
        .order_by(Slot.start)
    ).all()
    clashes = {s.id for s in busy.clashing_free_slots(db, user.id, now)}  # FR-34
    return [
        SlotOut(
            id=slot.id,
            start=slot.start,
            format=slot.format,
            duration_minutes=slot.duration_minutes,
            # A setup decides online or in person, as in the overview (review of PR #8).
            online=slot.online if setup_online is None else setup_online,
            track=slot.track,
            languages=slot.languages,
            booked=booking is not None,
            # #52; the card only until the session ended, here early (#54): the list drops it after
            # its planned end (review of #75 by CS 1, security review)
            booked_by=partner_out(
                profile, student_id=booking.booker_id, ended=booking.ended_at is not None
            )
            if booking
            else None,
            calendar_clash=slot.id in clashes,
        )
        for slot, booking, profile, setup_online in rows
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
    if user.id in rules.suspended_students(db, now):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You are suspended and cannot publish.")
    track, languages = topic(body, db.get(Profile, user.id))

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
        owner_id=user.id,
        start=start,
        format=body.format,
        duration_minutes=body.duration_minutes,
        track=track,
        languages=languages,
        online=body.online,
    )
    db.add(slot)
    db.commit()
    return SlotOut(
        id=slot.id,
        start=slot.start,
        format=slot.format,
        duration_minutes=slot.duration_minutes,
        online=slot.online,
        track=slot.track,
        languages=slot.languages,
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

"""Booking a slot (FR-7) and the overview of one's sessions (FR-17).

NFR-3, no double bookings: the database decides. A partial unique index allows one *active*
booking per slot (`uq_bookings_active_slot`); of two requests at the same moment, one insert
succeeds and the other gets an IntegrityError, answered with 409. The check with can_book
before that only gives clear messages; it is not what prevents the double booking.
"""

from datetime import timedelta

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import aliased

from app.api.setup import agree_by
from app.api.slots import clash, lock_student, person
from app.auth import CurrentUser
from app.db import DbSession, utcnow
from app.models import Booking, BookingSetup, BookingStatus, Profile, SetupAgreement, Slot
from app.repositories import is_booked, to_domain_slot
from app.schemas import BookingIn, BookingOut, OverviewOut
from app.services import rules

router = APIRouter(tags=["bookings"])

ALREADY_BOOKED = "Someone else booked this slot a moment ago. Choose another one."


@router.post("/bookings", status_code=status.HTTP_201_CREATED)
def book(body: BookingIn, user: CurrentUser, db: DbSession) -> BookingOut:
    """FR-7: book a free slot of another student."""
    now = utcnow()
    lock_student(db, user.id)  # a double click books once, and the clash check sees it
    # Lock the slot: it cannot be deleted while this booking is made (review of PR #5).
    slot = db.scalar(
        select(Slot).where(Slot.id == body.slot_id, Slot.deleted_at.is_(None)).with_for_update()
    )
    owner = db.get(Profile, slot.owner_id) if slot else None
    if slot is None or owner is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Slot not found.")

    domain_slot = to_domain_slot(slot, booked=is_booked(db, slot.id))
    suspended = rules.suspended_students(now)
    if not rules.can_book(user.id, domain_slot, suspended, now):
        # Same rule, spelled out for the message.
        if domain_slot.booked:
            raise HTTPException(status.HTTP_409_CONFLICT, ALREADY_BOOKED)
        if slot.owner_id == user.id:
            raise HTTPException(status.HTTP_409_CONFLICT, "You cannot book your own slot.")
        if user.id in suspended:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You are suspended and cannot book.")
        raise HTTPException(status.HTTP_409_CONFLICT, "This slot has already started or passed.")
    if slot.owner_id in suspended:  # FR-29: a suspended student's slots cannot be booked
        raise HTTPException(status.HTTP_409_CONFLICT, "This slot is no longer available.")
    problem = clash(db, user.id, slot.start, slot.start + timedelta(minutes=slot.duration_minutes))
    if problem:  # review of PR #5: nobody has two sessions at the same time
        raise HTTPException(status.HTTP_409_CONFLICT, problem)

    booking = Booking(slot_id=slot.id, booker_id=user.id)
    db.add(booking)
    try:
        db.commit()
    except IntegrityError:  # NFR-3: another booking won the race for this slot
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, ALREADY_BOOKED) from None
    # NFR-8 (package H, CS 2): the confirmation mail to both goes out here, right after the commit,
    # not through the 10-minute tick. Agreed with CS 2 in the review of PR #5: tell CS 2 before
    # changing this spot.
    return BookingOut(
        id=booking.id,
        start=slot.start,
        format=slot.format,
        duration_minutes=slot.duration_minutes,
        online=slot.online,
        role="booker",
        partner=person(owner),
        agree_by=agree_by(booking, slot, both_agreed=False, now=now),
    )


@router.get("/overview")
def overview(user: CurrentUser, db: DbSession) -> OverviewOut:
    """FR-17: upcoming bookings and past sessions, as booker and as slot owner."""
    now = utcnow()
    booker_profile = aliased(Profile)
    owner_profile = aliased(Profile)
    rows = db.execute(
        select(Booking, Slot, booker_profile, owner_profile)
        .join(Slot, Slot.id == Booking.slot_id)
        .join(booker_profile, booker_profile.student_id == Booking.booker_id)
        .join(owner_profile, owner_profile.student_id == Slot.owner_id)
        .where(
            Booking.status == BookingStatus.ACTIVE,
            or_(Booking.booker_id == user.id, Slot.owner_id == user.id),
        )
        .order_by(Slot.start)
    ).all()

    ids = [booking.id for booking, *_ in rows]
    setups = {
        s.booking_id: s
        for s in db.scalars(select(BookingSetup).where(BookingSetup.booking_id.in_(ids)))
    }
    agreed: dict[int, set[int]] = {}
    for agreement in db.scalars(select(SetupAgreement).where(SetupAgreement.booking_id.in_(ids))):
        agreed.setdefault(agreement.booking_id, set()).add(agreement.student_id)

    upcoming, past = [], []
    for booking, slot, booker, owner in rows:
        mine_to_book = booking.booker_id == user.id
        partner = owner if mine_to_book else booker
        setup = setups.get(booking.id)
        both = {booking.booker_id, slot.owner_id} <= agreed.get(booking.id, set())
        entry = BookingOut(
            id=booking.id,
            start=slot.start,
            format=slot.format,
            duration_minutes=slot.duration_minutes,
            online=setup.online if setup else slot.online,
            role="booker" if mine_to_book else "owner",
            partner=person(partner),
            setup=_setup_state(setup, agreed.get(booking.id, set()), user.id, partner.student_id),
            agree_by=agree_by(booking, slot, both, now),
        )
        ended = slot.start + timedelta(minutes=slot.duration_minutes) <= now
        (past if ended else upcoming).append(entry)
    past.reverse()  # newest first
    return OverviewOut(upcoming=upcoming, past=past)


def _setup_state(setup: BookingSetup | None, agreed: set[int], me: int, partner: int) -> str:
    """FR-11 for the overview: who has to act on the setup (see BookingOut.setup)."""
    if setup is None:
        return "none"
    if me in agreed and partner in agreed:
        return "agreed"
    if partner in agreed:
        return "you"
    return "partner" if me in agreed else "draft"

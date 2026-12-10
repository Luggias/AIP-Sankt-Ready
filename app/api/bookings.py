"""Booking a slot (FR-7), cancelling a session (FR-10) and the overview of one's sessions (FR-17).

NFR-3, no double bookings: the database decides. A partial unique index allows one *active*
booking per slot (`uq_bookings_active_slot`); of two requests at the same moment, one insert
succeeds and the other gets an IntegrityError, answered with 409. The check with can_book
before that only gives clear messages; it is not what prevents the double booking.
"""

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import aliased

from app.api.ratings import joined_in_time, no_show_refusal, received_out
from app.api.setup import (
    active_session,
    agree_by,
    can_join_calls,
    has_teams_meeting,
    proposal_expires,
    proposal_out,
)
from app.api.slots import card, clash, lock_student, open_own_slot, partner_out
from app.auth import CurrentUser
from app.db import DbSession, ReleasingRoute, release, utcnow
from app.models import (
    Booking,
    BookingSetup,
    BookingStatus,
    CancelReason,
    Point,
    Profile,
    Rating,
    SessionFile,
    SessionProposal,
    SetupAgreement,
    Slot,
)
from app.repositories import (
    MAX_SESSIONS_PER_PAIR,
    MAX_UPCOMING_BOOKINGS,
    booking_limit,
    is_booked,
    rating_closes_at,
    received_with_sessions,
    sub_feedback_received,
    to_domain_slot,
)
from app.schemas import BookingIn, BookingOut, CancelOut, OverviewOut
from app.services import calendar, rules, session_files, session_mail, video_call
from app.services.email import (
    EmailSender,
    booked_mail,
    booking_cancelled_mail,
    get_email_sender,
    you_cancelled_mail,
)
from domain.ratings_blacklist import NO_SHOW_DELAY
from domain.types import Reason

router = APIRouter(tags=["bookings"], route_class=ReleasingRoute)
# Cancellations this close to the start are real: the mail always goes out (review of PR #13).
CANCEL_MAIL_ALWAYS = timedelta(hours=48)
Mailer = Annotated[EmailSender, Depends(get_email_sender)]

ALREADY_BOOKED = "Someone else booked this slot a moment ago. Choose another one."
NOT_AVAILABLE = "This slot is no longer available."
REPLACE_GONE = "Your own slot at this time has changed. Nothing was booked; search again."
FULL = (
    f"You can have at most {MAX_UPCOMING_BOOKINGS} upcoming bookings. Cancel one or wait until "
    "one has taken place."
)
PAIR_FULL = (
    f"You can have at most {MAX_SESSIONS_PER_PAIR} upcoming sessions with the same student. "
    "Book someone else or wait until one has taken place."
)


@router.post("/bookings", status_code=status.HTTP_201_CREATED)
def book(body: BookingIn, user: CurrentUser, db: DbSession, mailer: Mailer) -> BookingOut:
    """FR-7: book a free slot of another student. FR-36: both get the calendar invitation."""
    now = utcnow()
    # Both students are locked, in the order of their ids (no deadlock when two book each other's
    # slots): a double click books once, the clash check sees it, and the sessions of both are
    # counted (#32) while nobody else books with them. The owner of a slot never changes.
    owner_id = db.scalar(select(Slot.owner_id).where(Slot.id == body.slot_id))
    for student_id in sorted({user.id, owner_id or user.id}):
        lock_student(db, student_id)
    # Lock the slot: it cannot be deleted while this booking is made (review of PR #5).
    slot = db.scalar(
        select(Slot).where(Slot.id == body.slot_id, Slot.deleted_at.is_(None)).with_for_update()
    )
    owner = db.get(Profile, slot.owner_id) if slot else None
    if slot is None or owner is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Slot not found.")

    domain_slot = to_domain_slot(slot, booked=is_booked(db, slot.id))
    suspended = rules.suspended_students(db, now)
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
        raise HTTPException(status.HTTP_409_CONFLICT, NOT_AVAILABLE)
    end = slot.start + timedelta(minutes=slot.duration_minutes)
    # Give up an own open slot at this time for this booking (the search offers it, with a second
    # confirmation; wish CS 2, 10.12.2026). It is deleted only together with the booking below.
    replaced = None
    if body.replace_slot_id is not None:
        replaced = open_own_slot(db, user.id, body.replace_slot_id, slot.start, end)
        if replaced is None:
            raise HTTPException(status.HTTP_409_CONFLICT, REPLACE_GONE)
    problem = clash(db, user.id, slot.start, end, except_slot=body.replace_slot_id)
    if problem:  # review of PR #5: nobody has two sessions at the same time
        raise HTTPException(status.HTTP_409_CONFLICT, problem)
    # #32: the bookings of the booker, the sessions of the two and the booked slots of the owner
    # (repositories.py); the search hides the slots that would hit the last two
    limit = booking_limit(db, user.id, slot.owner_id, now)
    if limit is not None:
        message = {"bookings": FULL, "pair": PAIR_FULL}.get(limit, NOT_AVAILABLE)
        raise HTTPException(status.HTTP_409_CONFLICT, message)

    if replaced is not None:  # same commit: if the booking loses the race, the slot stays
        replaced.deleted_at = now
    booking = Booking(slot_id=slot.id, booker_id=user.id)
    db.add(booking)
    invited = calendar.claim_entries(db, booking, (user.id, slot.owner_id))
    try:
        db.commit()
    except IntegrityError:  # NFR-3: another booking won the race for this slot
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, ALREADY_BOOKED) from None
    # NFR-8 (package H, CS 2): the confirmation mail to both goes out here, right after the commit,
    # not through the 10-minute tick. Agreed with CS 2 in the review of PR #5: tell CS 2 before
    # changing this spot. FR-36 (CS 1): it is the mail with the calendar invitation; CS 2 may
    # reword booked_mail into the confirmation of FR-8.
    link = calendar.session_link(booking.id)
    deadline = agree_by(booking, slot, both_agreed=False, now=now)
    for student in (user.id, slot.owner_id):
        to = calendar.email_of(db, student)
        item = calendar.entry(db, booking, slot, student)
        invite = calendar.invitation(item, to) if student in invited else None
        mail = booked_mail(  # FR-8: what was booked, what comes next, what cancelling costs
            to,
            item.partner,
            slot.start,
            link,
            student == user.id,
            invite,
            minutes=slot.duration_minutes,
            format=slot.format.value,
            agree_by=deadline,
            free_until=rules.free_cancel_until(slot.start),
            now=now,
        )
        release(db)  # nothing held while it is counted and sent (db.release)
        sent = session_mail.send(
            mailer,
            mail,
            sender=user.id,
            kind="invitation",
            booking_id=booking.id,
            own=student == user.id,
            entry=invite is not None,
        )
        if invite and not sent:  # a new booking: version 0 until the setup changes it
            calendar.release_entry(db, booking.id, student, sequence=0)
    return BookingOut(
        id=booking.id,
        start=slot.start,
        format=slot.format,
        duration_minutes=slot.duration_minutes,
        track=slot.track,
        languages=slot.languages,
        online=slot.online,
        role="booker",
        partner=card(owner),
        agree_by=deadline,
    )


@router.post("/bookings/{booking_id}/cancel")
def cancel(booking_id: int, user: CurrentUser, db: DbSession, mailer: Mailer) -> CancelOut:
    """FR-10: either student cancels an upcoming session.

    - Less than 24 h before the start, the one who cancels gets a point (BWL 2's
      cancellation_points); exactly 24 h before is still free.
    - After the start it is refused: otherwise a no-show (2 points) could be turned into a late
      cancellation (1 point) afterwards (CS 1, review of PR #11).
    - The booker cancels: the slot is free again for others. The owner cancels: the slot is
      withdrawn as well, since they cannot make it at that time [CS 1].
    - Both get a mail that removes the calendar entry (FR-37), within the limits of
      app/services/session_mail.py; the other student learns who cancelled.

    The booking row is locked like when saving a setup, so a cancellation by the tick job (FR-12)
    or by the partner in the same moment happens only once; the second gets 404.
    """
    now = utcnow()
    booking, slot = active_session(db, booking_id, user.id, lock=True)
    if now >= slot.start:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This session has already started and can no longer be cancelled.",
        )
    points = rules.cancellation_points(now, slot.start)
    booking.status = BookingStatus.CANCELLED
    booking.cancelled_at = now
    booking.cancelled_by = user.id
    booking.cancel_reason = CancelReason.BY_STUDENT
    session_files.drop(db, booking.id)  # #55: at once, not 7 days later
    if points:  # FR-10, FR-27: one late cancellation is one point (domain.types.POINTS)
        db.add(
            Point(
                student_id=user.id, reason=Reason.LATE_CANCELLATION, booking_id=booking.id, at=now
            )
        )
    by_owner = user.id == slot.owner_id
    if by_owner:
        slot.deleted_at = now
    booking.calendar_sequence += 1  # FR-37: the cancellation replaces the invitation
    db.commit()
    session_mail.give_back_deadline(booking, slot.start)  # FR-12 will not cancel it now

    partner_id = booking.booker_id if by_owner else slot.owner_id
    soon = slot.start - now < CANCEL_MAIL_ALWAYS  # a real cancellation: the partner must know
    # The Teams meeting is not ours to remove; the partner's mail says so (review of the Teams
    # button). The one who cancelled sees the same note in the overview.
    teams = has_teams_meeting(db.get(BookingSetup, booking.id))
    for student in (partner_id, user.id):
        to = calendar.email_of(db, student)
        item = calendar.entry(db, booking, slot, student)
        # FR-37: from whoever has the entry, also after turning invitations off (review of PR #14)
        removal = calendar.cancellation(item, to) if calendar.has_entry(booking, student) else None
        if student == partner_id:
            mail = booking_cancelled_mail(
                to, item.partner, slot.start, slot_open=not by_owner, calendar=removal, teams=teams
            )
        elif removal:
            mail = you_cancelled_mail(to, item.partner, slot.start, removal)
        else:  # the feed drops the session by itself; nothing to tell the one who cancelled
            continue
        release(db)  # nothing held while it is counted and sent (db.release)
        session_mail.send(
            mailer,
            mail,
            sender=user.id,
            kind="cancel",
            booking_id=booking.id,
            own=student == user.id,
            # A point: always; within 48 hours without one: past the partner's inbox limits, but
            # on the canceller's own limit, since it can be repeated (sixth round)
            always=points > 0 and student == partner_id,
            urgent=soon and student == partner_id,
            removal=removal is not None,
        )
    return CancelOut(points=points)


@router.get("/overview")
def overview(user: CurrentUser, db: DbSession) -> OverviewOut:
    """FR-17: upcoming bookings and past sessions, as booker and as slot owner."""
    now = utcnow()
    booker_profile = aliased(Profile)
    owner_profile = aliased(Profile)
    rows = db.execute(
        select(Booking, Slot, booker_profile, owner_profile)
        .join(Slot, Slot.id == Booking.slot_id)
        # outer: a deleted account has no profile, its sessions stay in the history (#52)
        .outerjoin(booker_profile, booker_profile.student_id == Booking.booker_id)
        .outerjoin(owner_profile, owner_profile.student_id == Slot.owner_id)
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
    joined = joined_in_time(db, [(b.id, s.start) for b, s, *_ in rows])  # A12: no-show refused
    proposals = {  # #54: open ones only, like setup.open_proposal
        p.booking_id: p
        for p in db.scalars(select(SessionProposal).where(SessionProposal.booking_id.in_(ids)))
    }
    partner_files = dict(  # #55: the PDFs the partner added, for a mark in the overview
        db.execute(
            select(SessionFile.booking_id, func.count())
            .where(SessionFile.booking_id.in_(ids), SessionFile.uploader_id != user.id)
            .group_by(SessionFile.booking_id)
        ).all()
    )

    mine = set(  # FR-13: the sessions I rated already
        db.scalars(
            select(Rating.booking_id).where(Rating.booking_id.in_(ids), Rating.rater_id == user.id)
        )
    )
    partners = {s.owner_id if b.booker_id == user.id else b.booker_id for b, s, *_ in rows}
    public = rules.public_scores(db, partners, now)  # FR-15
    # FR-17: the partners' revealed ratings of me, by booking
    received = {r.booking_id: (r, s) for r, s in received_with_sessions(db, user.id, now)}
    sub = sub_feedback_received(db, user.id, received)  # FR-13, with the rating (FR-17)

    joinable = can_join_calls(db, user.id, now)  # ADR-0006: "Join" only if the token is given
    upcoming, past = [], []
    for booking, slot, booker, owner in rows:
        mine_to_book = booking.booker_id == user.id
        partner = owner if mine_to_book else booker  # None: a deleted account (#52)
        partner_id = slot.owner_id if mine_to_book else booking.booker_id
        setup = setups.get(booking.id)
        call = bool(setup and setup.online and setup.video_call)
        opens, closes = video_call.window(slot.start, slot.duration_minutes, booking.ended_at)
        both = {booking.booker_id, slot.owner_id} <= agreed.get(booking.id, set())
        refusal = no_show_refusal(  # FR-26 with A12: what the rating route would answer
            slot.owner_id,
            booking.booker_id,
            agreed.get(booking.id, set()),
            setup,
            start=slot.start,
            ended_at=booking.ended_at,
            ended_by=booking.ended_by,
            joined=joined.get(booking.id, set()),
            against=partner_id,
        )
        planned_end = slot.start + timedelta(minutes=slot.duration_minutes)
        ended = booking.ended_at is not None or planned_end <= now  # #54: also ended early
        entry = BookingOut(
            id=booking.id,
            start=slot.start,
            format=slot.format,
            duration_minutes=slot.duration_minutes,
            track=slot.track,
            languages=slot.languages,
            online=setup.online if setup else slot.online,
            video_call=call,
            call_available=call and joinable and booking.ended_at is None,  # #54
            call_opens_at=opens,
            call_closes_at=closes,
            role="booker" if mine_to_book else "owner",
            partner=partner_out(
                partner, *public.get(partner_id, (None, None)), student_id=partner_id, ended=ended
            ),
            setup=_setup_state(setup, agreed.get(booking.id, set()), user.id, partner_id),
            agree_by=agree_by(booking, slot, both, now),
            # #52: with a deleted account only a no-show is left; without one, nothing to rate
            rating=(rating := _rating_state(booking.id in mine, slot, now, partner, refusal)),
            rate_until=rating_closes_at(slot) if rating == "open" else None,
            # FR-26: from 15 minutes after the start, only when a report is allowed (ratings.py)
            no_show_from=slot.start + NO_SHOW_DELAY if refusal is None else None,
            no_show_refusal=refusal,
            received=received_out(*received[booking.id], *sub.get(booking.id, (None, {})))
            if booking.id in received
            else None,
            partner_files=partner_files.get(booking.id, 0),
            proposal=proposal_out(proposal, slot, user.id)
            if (proposal := proposals.get(booking.id)) and now < proposal_expires(proposal, slot)
            else None,
        )
        (past if ended else upcoming).append(entry)
    past.reverse()  # newest first
    status = rules.status_of(db, user.id, now)  # FR-27, FR-28: for a notice with a link
    return OverviewOut(
        upcoming=upcoming, past=past, points=status.points, suspended_until=status.suspended_until
    )


def _rating_state(
    rated: bool, slot: Slot, now, partner: Profile | None, refusal: str | None
) -> str | None:
    """FR-13 for the overview (see BookingOut.rating); the same window as validate_rating. A
    deleted account (``partner`` None, #52) can only still be reported as a no-show: when that is
    refused too, there is nothing to rate (design feedback of Lukas, 8.12.2026)."""
    if rated:
        return "done"
    if partner is None and refusal is not None:
        return None
    return "open" if slot.start <= now <= rating_closes_at(slot) else None


def _setup_state(setup: BookingSetup | None, agreed: set[int], me: int, partner: int) -> str:
    """FR-11 for the overview: who has to act on the setup (see BookingOut.setup)."""
    if setup is None:
        return "none"
    if me in agreed and partner in agreed:
        return "agreed"
    if partner in agreed:
        return "you"
    return "partner" if me in agreed else "draft"

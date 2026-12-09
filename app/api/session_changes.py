"""Changes to a booked session besides its setup (#54, weekly of 2.12.2026): propose a new time or
to cancel, and end the session early.

Proposals [CS 1]:

* Either student proposes a new start (same length and format) or to cancel. One open proposal
  per session; a new one replaces the old (``SessionProposal``, keyed by the booking).
* The partner accepts it in the version they saw (``created_at``, like agreeing to the setup) or
  declines it; the one who proposed may withdraw it. Declined or withdrawn, the row is deleted:
  the session simply stays. A decline sends the one who proposed a mail, so they learn of it
  (feedback of Lukas, 8.12.2026); withdrawing sends none. Each answer to a proposal no longer
  open is 409 with GONE, declining and withdrawing too, and the page says why (as for A12's
  changes to the frozen setup, review of #62 by CS 2). Except after an agreed cancellation: the
  session is gone, and every route of it is 404, as is the page (review of #69 by CS 2).
* A proposal lapses at the start of the session, a new time also at its own start (the earlier of
  the two, setup.proposal_expires). The pages then show none, and it cannot be accepted.
* A new time is checked when it is proposed and again when it is accepted, since the calendars may
  have changed in between: in the future, at most 90 days ahead, on the quarter hour, no overlap
  with other slots or sessions of either student (slots.clash), nobody suspended (BWL 2's
  can_move, rules.py). A suspended student cannot propose anything.
* Accepted, the session moves: ``slots.start`` changes, the calendar entries get the new time
  (FR-37: a REQUEST with a higher SEQUENCE and the same UID), the feed shows it by itself. If
  earlier bookings, cancelled, share the slot (FR-10 opens it again), the session moves to a
  slot row of its own instead, and the old one is withdrawn: their points keep the time they
  were for (blacklist page, NFR-4; review of #61 by CS 2). A Teams meeting stays at the old
  time; the mail says so, like a cancellation does. The
  reminders follow: FR-9's reminder and FR-12's reminder and deadline count from the new start
  (the deadline's mails paid ahead for the old one are given back). Moved to less than 24 h
  before the new start, the setup has no deadline, like a booking made then (#57,
  ``bookings.moved_at``). The setup and its agreements stay: the time is not part of it. Tokens
  got for the call at the old time no longer count as a join (A12), and an open change to the
  frozen setup lapses (review of #62 by CS 2).
* An agreed cancellation cancels like FR-10, but without a point (BWL 2's cancellation_points with
  ``agreed_by_both``), also less than 24 h before the start. Who proposed it counts as the one who
  cancelled: the booker, and the slot is open again; the owner, and it is withdrawn. The normal
  cancellation (bookings.py) stays possible at any time. The proposal, its mail and the page say
  the points BWL 2's rule gives at that moment, not a fixed "none" (review of #61 by CS 2), and
  accepting later keeps them (approval of #61 by CS 2, setup.agreed_cancel_points).

Ending early: either student ends the session for both, between its start and its planned end
(``bookings.ended_at``). The call then gives no token any more (call.py), and the pages count the
session as past. Calendar entries and the slot stay as planned. Ended before a no-show could be
reported (15 minutes after the start), neither of the two can report one, except against the one
who ended it when only the other got a token for the video call in the app (A12,
ratings.ENDED_EARLY, re-review of #62 by CS 2).

Mails, within the limits of session_mail.py: a proposal and a move count like a setup change
(``invitation``), and so does a decline; an agreed cancellation like a cancellation. Withdrawing
and ending send none.

Concurrency: every change locks the booking row, like saving a setup. Accepting a new time first
locks both students, in the order of book() (bookings.py), so a slot they publish or a session
they book at the same moment either comes first and clashes, or sees the moved session.
"""

from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import AwareDatetime
from sqlalchemy import select

from app.api.bookings import CANCEL_MAIL_ALWAYS
from app.api.setup import (
    active_session,
    agreed_cancel_points,
    drop_call_joins,
    has_teams_meeting,
    open_proposal,
    proposal_expires,
    setup_out,
)
from app.api.slots import MAX_AHEAD, clash, lock_student
from app.auth import CurrentUser
from app.db import DbSession, ReleasingRoute, release, utcnow
from app.models import (
    Booking,
    BookingSetup,
    BookingStatus,
    CancelReason,
    Point,
    Profile,
    ProposalKind,
    SessionProposal,
    SetupProposal,
    Slot,
)
from app.repositories import to_domain_slot
from app.schemas import AcceptOut, ProposalAnswerIn, ProposalIn, SetupOut
from app.services import calendar, rules, session_files, session_mail
from app.services.email import (
    EmailSender,
    cancel_agreed_mail,
    get_email_sender,
    proposal_declined_mail,
    proposal_mail,
    session_moved_mail,
)
from domain import types as d
from domain.types import Reason

router = APIRouter(tags=["session changes"], route_class=ReleasingRoute)
Mailer = Annotated[EmailSender, Depends(get_email_sender)]

CONFLICT = status.HTTP_409_CONFLICT
INVALID = status.HTTP_422_UNPROCESSABLE_CONTENT
# Like the version of a setup (setup.agree): Postgres keeps microseconds, the browser may round.
SAME_VERSION = timedelta(microseconds=1)

CHANGED = "The proposal has just changed. Check it again."
GONE = "This proposal is no longer open: accepted, declined, withdrawn or lapsed meanwhile."
PARTNER_BUSY = "Your partner has another slot or session at this time."


def _partner(booking: Booking, slot: Slot, user_id: int) -> int:
    return booking.booker_id if user_id == slot.owner_id else slot.owner_id


def _not_started(slot: Slot, now: datetime) -> None:
    if slot.start <= now:
        raise HTTPException(CONFLICT, "This session has already started.")


def _check_start(start: datetime | None, slot: Slot, now: datetime) -> datetime:
    """The rules of publishing a slot (slots.publish_slot), and a start that is new."""
    if start is None:
        raise HTTPException(INVALID, "Choose the new start.")
    if start <= now:
        raise HTTPException(INVALID, "Choose a time in the future.")
    if start > now + MAX_AHEAD:
        raise HTTPException(INVALID, "Choose a time within the next 90 days.")
    if start.minute % 15 or start.second or start.microsecond:
        raise HTTPException(INVALID, "Choose a start on the quarter hour.")
    if start == slot.start:
        raise HTTPException(INVALID, "The session already starts then. Choose another time.")
    return start


def _check_move(
    db, booking: Booking, slot: Slot, start: datetime, user_id: int, now: datetime
) -> None:
    """BWL 2's rule for a new time (rules.can_move), then the calendars of both students without
    the session itself (slots.clash, #54: no overlap with other slots or sessions of both)."""
    suspended = rules.suspended_students(db, now)
    moving = d.Booking(
        booking_id=booking.id,
        slot=to_domain_slot(slot, booked=True),
        booker_id=booking.booker_id,
        agreed=frozenset(),
        booked_at=booking.created_at,
        moved_at=booking.moved_at,
    )
    if not rules.can_move(moving, start, suspended, now):
        raise HTTPException(CONFLICT, "This session cannot move to that time.")
    end = start + timedelta(minutes=slot.duration_minutes)
    for student in (user_id, _partner(booking, slot, user_id)):
        problem = clash(db, student, start, end, except_slot=slot.id)
        if problem:
            raise HTTPException(CONFLICT, problem if student == user_id else PARTNER_BUSY)


@router.post("/bookings/{booking_id}/proposal")
def propose(
    booking_id: int, body: ProposalIn, user: CurrentUser, db: DbSession, mailer: Mailer
) -> SetupOut:
    """#54: propose a new time or to cancel; replaces an open proposal of either student."""
    now = utcnow()
    booking, slot = active_session(db, booking_id, user.id, lock=True)
    _not_started(slot, now)
    if user.id in rules.suspended_students(db, now):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "You are suspended and cannot propose changes."
        )
    start = None
    if body.kind == "time":
        start = _check_start(body.start, slot, now)
        _check_move(db, booking, slot, start, user.id, now)
    elif body.start is not None:
        raise HTTPException(INVALID, "A proposal to cancel has no start.")

    # Review of #77 by CS 1: the same proposal again (a second tab, a second click) changes
    # nothing. A new created_at would make the partner's answer to the version seen a 409, and
    # the partner would get the same mail twice.
    open_one = open_proposal(db, booking, slot, now)
    if (
        open_one is not None
        and open_one.proposer_id == user.id
        and open_one.kind == ProposalKind(body.kind)
        and open_one.start == start
    ):
        return setup_out(db, booking, slot, user.id)

    # Changed in place, not deleted and added: one flush could insert before it deletes.
    proposal = db.get(SessionProposal, booking.id)
    if proposal is None:
        proposal = SessionProposal(booking_id=booking.id)
        db.add(proposal)
    proposal.proposer_id = user.id
    proposal.kind = ProposalKind(body.kind)
    proposal.start = start
    proposal.created_at = now
    db.commit()

    partner_id = _partner(booking, slot, user.id)
    mail = proposal_mail(
        calendar.email_of(db, partner_id),
        db.get(Profile, user.id).name,
        slot.start,
        calendar.session_link(booking.id),
        new_start=start,
        expires=proposal_expires(proposal, slot),
        points=agreed_cancel_points(slot, proposal.created_at) if start is None else 0,
    )
    release(db)  # nothing held while it is counted and sent (db.release)
    session_mail.send(mailer, mail, sender=user.id, kind="invitation", booking_id=booking.id)
    return setup_out(db, booking, slot, user.id)


@router.delete("/bookings/{booking_id}/proposal")
def drop_proposal(
    booking_id: int,
    created_at: Annotated[AwareDatetime, Query()],
    user: CurrentUser,
    db: DbSession,
    mailer: Mailer,
) -> SetupOut:
    """#54: decline the partner's proposal or withdraw one's own, in the version seen. Nothing
    else changes; a decline mails the one who proposed it. One no longer open is 409 like
    accepting it: 200 said the answer went through, and the page dropped its card without a
    word. After an agreed cancellation it is 404 (active_session), like the session page itself.

    Review of #77 by CS 1: the decline mail has a pair of its own (kind "decline",
    rate_limit.decline_mails_by_pair): on the invitation pairs it would use up the mails that move
    the proposer's calendar entry or carry their own entries. It counts on the budget of the one
    who proposed (sender=proposer): each new proposal would otherwise cost the one who declines."""
    booking, slot = active_session(db, booking_id, user.id, lock=True)
    proposal = open_proposal(db, booking, slot, utcnow())
    if proposal is None:
        raise HTTPException(CONFLICT, GONE)
    if abs(proposal.created_at - created_at) > SAME_VERSION:
        raise HTTPException(CONFLICT, CHANGED)
    proposer, new_start = proposal.proposer_id, proposal.start
    db.delete(proposal)
    db.commit()
    if proposer != user.id:  # declined, not withdrawn
        mail = proposal_declined_mail(
            calendar.email_of(db, proposer),
            db.get(Profile, user.id).name,
            slot.start,
            calendar.session_link(booking.id),
            new_start=new_start,
        )
        release(db)  # nothing held while it is counted and sent (db.release)
        session_mail.send(mailer, mail, sender=proposer, kind="decline", booking_id=booking.id)
    return setup_out(db, booking, slot, user.id)


@router.post("/bookings/{booking_id}/proposal/accept")
def accept_proposal(
    booking_id: int, body: ProposalAnswerIn, user: CurrentUser, db: DbSession, mailer: Mailer
) -> AcceptOut:
    """#54: accept the partner's proposal, in the version seen: the session moves, or it is
    cancelled without points."""
    now = utcnow()
    booking, slot = active_session(db, booking_id, user.id)  # who takes part, not locked yet
    for student in sorted((slot.owner_id, booking.booker_id)):
        lock_student(db, student)  # the order of book(), see the top
    booking, slot = active_session(db, booking_id, user.id, lock=True)
    _not_started(slot, now)
    proposal = open_proposal(db, booking, slot, now)
    if proposal is None:
        raise HTTPException(CONFLICT, GONE)
    if abs(proposal.created_at - body.created_at) > SAME_VERSION:
        raise HTTPException(CONFLICT, CHANGED)
    if proposal.proposer_id == user.id:
        raise HTTPException(CONFLICT, "Your partner has to accept your proposal.")
    if proposal.kind == ProposalKind.TIME:
        slot = _move(db, mailer, booking, slot, proposal, user.id, now)
        return AcceptOut(cancelled=False, setup=setup_out(db, booking, slot, user.id))
    _cancel(db, mailer, booking, slot, proposal, user.id, now)
    return AcceptOut(cancelled=True)


def _move(
    db,
    mailer: EmailSender,
    booking: Booking,
    slot: Slot,
    proposal: SessionProposal,
    user_id: int,
    now: datetime,
) -> Slot:
    """The session moves to the proposed start; both get the updated calendar entry (FR-37).
    Returns the slot of the session, a new one if earlier bookings share the old (see the top)."""
    new_start = proposal.start
    if new_start is None:  # a proposal of a new time always has one (propose)
        raise HTTPException(CONFLICT, GONE)
    _check_move(db, booking, slot, new_start, user_id, now)  # again: the calendars may have changed
    old_start = slot.start
    reminded = booking.setup_reminded_at is not None
    shared = db.scalar(
        select(Booking.id).where(Booking.slot_id == slot.id, Booking.id != booking.id).limit(1)
    )
    if shared is None:
        slot.start = new_start
    else:  # earlier bookings keep the old time (see the top)
        old = slot
        slot = Slot(
            owner_id=old.owner_id,
            start=new_start,
            duration_minutes=old.duration_minutes,
            format=old.format,
            track=old.track,
            languages=list(old.languages),
            online=old.online,
        )
        db.add(slot)
        db.flush()
        booking.slot_id = slot.id
        old.deleted_at = now  # nobody books the old time again: the owner moved away from it
    # The reminders follow the new time: FR-12 reminds and decides again, FR-9 reminds again.
    # FR-12 counts from now (#57, BWL 2's setup_status): moved to less than 24 h before the new
    # start, the setup has no deadline, like a booking made then.
    booking.moved_at = now
    booking.setup_reminded_at = None
    booking.reminded_at = None
    # A12 (review of #62 by CS 2): a token for the old time is no join to the new one (else it
    # would protect from a no-show then), and an open change to the frozen setup was asked for
    # the old time; it lapses, and the mail says so.
    drop_call_joins(db, booking.id)
    change = db.get(SetupProposal, booking.id)
    change_lapsed = change is not None
    if change is not None:
        db.delete(change)
    db.delete(proposal)
    booking.calendar_sequence += 1  # FR-37: the calendars take the new time
    students = (slot.owner_id, booking.booker_id)
    claimed = calendar.claim_entries(db, booking, students)
    sequence = booking.calendar_sequence
    entries = [s for s in students if calendar.has_entry(booking, s)]  # under the lock
    # #66: the update brings a declined entry back, like a setup change (setup.save_setup)
    again = calendar.take_back_declines(booking, entries)
    db.commit()
    if reminded:  # the deadline's mails were paid for the old start (session_mail)
        session_mail.give_back_deadline_at(old_start)

    teams = has_teams_meeting(db.get(BookingSetup, booking.id))
    link = calendar.session_link(booking.id)
    for student in (_partner(booking, slot, user_id), user_id):  # who proposed it first
        if student == user_id and student not in entries:
            continue  # accepted it on the page; the feed shows the new time by itself
        to = calendar.email_of(db, student)
        item = calendar.entry(db, booking, slot, student)
        invite = calendar.invitation(item, to) if student in entries else None
        mail = session_moved_mail(
            to,
            item.partner,
            old_start,
            new_start,
            link,
            student == user_id,
            invite,
            teams=teams,
            change_lapsed=change_lapsed,
        )
        release(db)  # nothing held while it is counted and sent (db.release)
        sent = session_mail.send(
            mailer,
            mail,
            sender=user_id,
            kind="invitation",
            booking_id=booking.id,
            own=student == user_id,
            entry=student in claimed,
        )
        if student in claimed and not sent:
            calendar.release_entry(db, booking.id, student, sequence)
        if student in again and not sent:  # the calendar still has no entry: the decline stands
            calendar.restore_decline(db, booking.id, student, sequence)
    return slot


def _cancel(
    db,
    mailer: EmailSender,
    booking: Booking,
    slot: Slot,
    proposal: SessionProposal,
    user_id: int,
    now: datetime,
) -> None:
    """Both agreed: cancelled like FR-10 (bookings.cancel), by the one who proposed it, without a
    point while BWL 2's rule gives none. The points of the moment it was proposed, which its mail
    said (approval of #61 by CS 2)."""
    points = agreed_cancel_points(slot, proposal.created_at)
    proposer = proposal.proposer_id
    booking.status = BookingStatus.CANCELLED
    booking.cancelled_at = now
    booking.cancelled_by = proposer
    booking.cancel_reason = CancelReason.AGREED
    session_files.drop(db, booking.id)  # #55
    if points:  # FR-10, FR-27, if BWL 2 ever counts one: for the one who cancelled
        db.add(
            Point(
                student_id=proposer, reason=Reason.LATE_CANCELLATION, booking_id=booking.id, at=now
            )
        )
    by_owner = proposer == slot.owner_id
    if by_owner:
        slot.deleted_at = now  # as in FR-10: the owner cannot make it at that time
    db.delete(proposal)
    booking.calendar_sequence += 1  # FR-37: the cancellation replaces the invitation
    db.commit()
    session_mail.give_back_deadline(booking, slot.start)  # FR-12 will not cancel it now

    soon = slot.start - now < CANCEL_MAIL_ALWAYS  # as in bookings.cancel
    teams = has_teams_meeting(db.get(BookingSetup, booking.id))
    for student in (proposer, user_id):
        to = calendar.email_of(db, student)
        item = calendar.entry(db, booking, slot, student)
        removal = calendar.cancellation(item, to) if calendar.has_entry(booking, student) else None
        if student == user_id and removal is None:
            continue  # agreed on the page; the feed drops the session by itself
        mail = cancel_agreed_mail(
            to,
            item.partner,
            slot.start,
            student == user_id,
            removal,
            slot_open=student == slot.owner_id and not by_owner,
            teams=teams,
            points=points,
        )
        release(db)  # nothing held while it is counted and sent (db.release)
        session_mail.send(
            mailer,
            mail,
            sender=user_id,
            kind="cancel",
            booking_id=booking.id,
            own=student == user_id,
            # As in bookings.cancel, for the one who did not click (review of #61 by CS 2): there
            # the partner of who cancelled, here who proposed it, who counts as the one who
            # cancelled but learns from this mail alone that it happened, and of a point.
            always=points > 0 and student == proposer,
            urgent=soon and student == proposer,
            removal=removal is not None,
        )


@router.post("/bookings/{booking_id}/end")
def end_session(booking_id: int, user: CurrentUser, db: DbSession) -> SetupOut:
    """#54: end the session for both, from its start until its planned end. Ending it again is
    no error: both may click at the same moment."""
    now = utcnow()
    booking, slot = active_session(db, booking_id, user.id, lock=True)
    if booking.ended_at is None:
        if now < slot.start:
            raise HTTPException(CONFLICT, "The session has not started yet.")
        if now >= slot.start + timedelta(minutes=slot.duration_minutes):
            raise HTTPException(CONFLICT, "The session is already over.")
        booking.ended_at = now
        booking.ended_by = user.id  # the page says who (review of #61 by CS 2)
        db.commit()
    return setup_out(db, booking, slot, user.id)

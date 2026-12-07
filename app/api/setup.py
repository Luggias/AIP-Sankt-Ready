"""Session setup (FR-11): the two students agree on focus, online or in person, link or place,
and preparation.

How it works [CS 1, package E]:

* Either student proposes a setup by saving it; saving counts as their own agreement once it
  has a link, a place or the video call in the app (before that it is a draft).
* Any change resets the other's agreement (FR-12: they agree to the current setup only).
* The other agrees to exactly the version they saw (`version`); if it changed in the meantime,
  they get 409 and look again.
* Until a setup is saved, the page shows defaults (online or in person from the slot).
* Setups can be changed until the session starts.

Cancelling a session (FR-10) is in bookings.py.

Not here: the deadline of FR-12 (remind 48 h, cancel 24 h before the start without agreement,
none for bookings made less than 24 h before). That is BWL 2's `setup_status`, run by the tick
job (app/services/jobs.py, setup_deadlines). The pages only show it (`agree_by`).

Concurrency: saving and agreeing lock the booking row, so the two students' requests for the
same session run one after the other.
"""

from datetime import datetime, timedelta
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select

from app.api.slots import person
from app.auth import CurrentUser
from app.config import get_settings
from app.db import DbSession, ReleasingRoute, release, utcnow
from app.models import (
    Booking,
    BookingSetup,
    BookingStatus,
    Profile,
    SessionProposal,
    SetupAgreement,
    Slot,
    User,
)
from app.schemas import AgreeIn, ProposalOut, SetupIn, SetupOut
from app.services import calendar, rules, session_mail, video_call
from app.services.email import (
    EmailSender,
    entry_again_mail,
    get_email_sender,
    setup_changed_mail,
)

router = APIRouter(tags=["setup"], route_class=ReleasingRoute)
Mailer = Annotated[EmailSender, Depends(get_email_sender)]

NOT_FOUND = "Session not found."


def active_session(db, booking_id: int, user_id: int, lock: bool = False) -> tuple[Booking, Slot]:
    """The active booking with its slot, if the user takes part; otherwise 404."""
    active = (Booking.id == booking_id, Booking.status == BookingStatus.ACTIVE)
    if lock:
        # Read again, not from the session's cache: a change may have come in between. The slot
        # in a query of its own, after the lock: a query that waited for the lock returns the
        # other rows of a join as they were when it began (Postgres; jobs._slot_of, review of
        # #61), so a call token waiting for a move would see the old start (review of #62 by CS 2).
        fresh = {"populate_existing": True}
        booking = db.scalar(
            select(Booking).where(*active).with_for_update().execution_options(**fresh)
        )
        slot = None
        if booking is not None:
            slot = db.scalar(
                select(Slot).where(Slot.id == booking.slot_id).execution_options(**fresh)
            )
    else:
        row = db.execute(
            select(Booking, Slot).join(Slot, Slot.id == Booking.slot_id).where(*active)
        ).first()
        booking, slot = (None, None) if row is None else (row.Booking, row.Slot)
    if booking is None or slot is None or user_id not in (booking.booker_id, slot.owner_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    return booking, slot


# Work or school accounts, personal accounts, and the newer address for work or school links
# (review of PR #16 by CS 2). Subdomains count too.
TEAMS_HOSTS = ("teams.microsoft.com", "teams.live.com", "teams.cloud.microsoft")


def has_teams_meeting(setup: BookingSetup | None) -> bool:
    """The saved setup links a Teams meeting, judged by the host, so
    "https://x.ch/teams.microsoft.com" is not one. Its meeting stays in the calendars after a
    cancellation, so the cancellation mail and the overview say so (review of the Teams button).
    The only place that decides it: the frontend reads ``SetupOut.teams_meeting``."""
    if setup is None or not setup.online:
        return False
    host = (urlsplit(setup.location.strip()).hostname or "").lower()
    return any(host == h or host.endswith("." + h) for h in TEAMS_HOSTS)


def complete(setup: BookingSetup) -> bool:
    """A setup both can agree to: it says where to meet (a link, a place or the video call)."""
    return bool(setup.location) or setup.video_call


def setup_out(db, booking: Booking, slot: Slot, user_id: int) -> SetupOut:
    """The session page (FR-11), with the open proposal and the early end of #54."""
    now = utcnow()
    partner_id = slot.owner_id if booking.booker_id == user_id else booking.booker_id
    setup = db.get(BookingSetup, booking.id)
    agreed = set(
        db.scalars(select(SetupAgreement.student_id).where(SetupAgreement.booking_id == booking.id))
    )
    opens, closes = video_call.window(slot.start, slot.duration_minutes, booking.ended_at)
    me = db.get(User, user_id)
    return SetupOut(
        booking_id=booking.id,
        start=slot.start,
        format=slot.format,
        duration_minutes=slot.duration_minutes,
        track=slot.track,
        languages=slot.languages,
        role="booker" if booking.booker_id == user_id else "owner",
        partner=person(db.get(Profile, partner_id)),
        partner_email=db.scalar(select(User.email).where(User.id == partner_id)),
        teams_meeting=has_teams_meeting(setup),
        proposed=setup is not None,
        version=setup.updated_at if setup else None,
        focus=setup.focus if setup else "",
        online=setup.online if setup else slot.online,
        location=setup.location if setup else "",
        preparation=setup.preparation if setup else "",
        video_call=setup.video_call if setup else False,
        video_call_available=get_settings().video_call_enabled,
        call_available=bool(setup and setup.video_call)
        and booking.ended_at is None  # #54
        and can_join_calls(db, user_id, now),
        call_opens_at=opens,
        call_closes_at=closes,
        call_notice_accepted=me.call_notice_at is not None,
        agreed_by_me=user_id in agreed,
        agreed_by_partner=partner_id in agreed,
        agree_by=agree_by(booking, slot, {user_id, partner_id} <= agreed, now),
        editable=slot.start > now,
        free_cancel_until=_free_cancel_until(slot),
        proposal=_proposal_out(open_proposal(db, booking, slot, now), slot, user_id),
        agreed_cancel_points=agreed_cancel_points(slot, now),
        ended_at=booking.ended_at,
        ended_by=(
            None if booking.ended_by is None else "me" if booking.ended_by == user_id else "partner"
        ),
        entry_declined=calendar.declined(booking, user_id),
    )


def proposal_expires(proposal: SessionProposal, slot: Slot) -> datetime:
    """#54: a proposal lapses at the start of the session, a new time also at its own start."""
    return min(slot.start, proposal.start) if proposal.start is not None else slot.start


def open_proposal(db, booking: Booking, slot: Slot, now: datetime) -> SessionProposal | None:
    """#54: the session's proposal while it can still be accepted (session_changes.py)."""
    proposal = db.get(SessionProposal, booking.id)
    if proposal is None or now >= proposal_expires(proposal, slot):
        return None
    return proposal


def _proposal_out(proposal: SessionProposal | None, slot: Slot, user_id: int) -> ProposalOut | None:
    if proposal is None:
        return None
    return ProposalOut(
        kind=proposal.kind.value,
        start=proposal.start,
        by_me=proposal.proposer_id == user_id,
        created_at=proposal.created_at,
        expires_at=proposal_expires(proposal, slot),
        points=(agreed_cancel_points(slot, proposal.created_at) if proposal.start is None else 0),
    )


def agreed_cancel_points(slot: Slot, proposed_at: datetime) -> int:
    """#54: the points of a cancellation both agree to, for the one who proposed it (BWL 2's
    rule, 0 so far). The proposal, its mail and the page say them (review of #61 by CS 2: they
    said "without points" in any case). Counted for the moment of the proposal, also when it is
    accepted later: if BWL 2 counts points by time (#57), the one asked could otherwise wait
    until the cancellation costs the other a point the mail did not mention (approval of #61 by
    CS 2)."""
    return rules.cancellation_points(proposed_at, slot.start, agreed_by_both=True)


def _free_cancel_until(slot: Slot) -> datetime | None:
    """FR-10: until when cancelling gives no point; None once it does (the page then warns)."""
    free = rules.free_cancel_until(slot.start)
    return free if utcnow() < free else None


def can_join_calls(db: DbSession, user_id: int, now: datetime) -> bool:
    """ADR-0006: what the call token (api/call.py) checks besides the session and its times: Zoom
    keys on the server and no suspension (FR-28). The overview and the session page offer "Join"
    only then; before, the click ended in 503 or 403 (review of #34 by CS 2)."""
    return get_settings().video_call_enabled and user_id not in rules.suspended_students(db, now)


def agree_by(booking: Booking, slot: Slot, both_agreed: bool, now: datetime) -> datetime | None:
    """FR-12: the deadline the pages show, while it still matters (see BookingOut.agree_by). Not
    once it is too late for the reminder that was not sent (rules.REMIND_AT_LEAST)."""
    deadline = rules.setup_deadline(booking.created_at, slot.start)
    if deadline and booking.setup_reminded_at is None and now > deadline - rules.REMIND_AT_LEAST:
        return None
    return deadline if deadline and not both_agreed and now < deadline else None


def _not_started(slot: Slot) -> None:
    if slot.start <= utcnow():
        raise HTTPException(status.HTTP_409_CONFLICT, "This session has already started.")


@router.get("/bookings/{booking_id}/setup")
def get_setup(booking_id: int, user: CurrentUser, db: DbSession) -> SetupOut:
    booking, slot = active_session(db, booking_id, user.id)
    return setup_out(db, booking, slot, user.id)


@router.put("/bookings/{booking_id}/setup")
def save_setup(
    booking_id: int, body: SetupIn, user: CurrentUser, db: DbSession, mailer: Mailer
) -> SetupOut:
    """Propose or change the setup. Saving agrees to it; a change resets the partner's agreement."""
    booking, slot = active_session(db, booking_id, user.id, lock=True)
    _not_started(slot)
    setup = db.get(BookingSetup, booking.id)
    first = setup is None  # the first proposal: the mail says "proposed", not "changed"
    # Without Zoom keys the option is not offered; a setup that already has it may keep it.
    had_call = setup is not None and setup.video_call
    if body.video_call and not had_call and not get_settings().video_call_enabled:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "The video call in Sankt Ready is not available. Paste a meeting link instead.",
        )
    fields = body.model_dump()
    changed = setup is None or any(getattr(setup, key) != value for key, value in fields.items())
    if setup is None:
        setup = BookingSetup(booking_id=booking.id, **fields, updated_at=utcnow())
        db.add(setup)
    elif changed:
        for key, value in fields.items():
            setattr(setup, key, value)
        setup.updated_at = utcnow()  # a new version: who agreed before has to agree again
        db.execute(delete(SetupAgreement).where(SetupAgreement.booking_id == booking.id))
    claimed: list[int] = []
    students = (slot.owner_id, booking.booker_id)
    if changed:
        booking.calendar_sequence += 1  # FR-37: the calendars take the new version
        claimed = calendar.claim_entries(db, booking, students)
    # Decided here, under the lock, not after the commit (fifth round): who gets the entry
    sequence = booking.calendar_sequence
    entries = [s for s in students if calendar.has_entry(booking, s)]
    # #66: the update brings a declined entry back
    again = calendar.take_back_declines(booking, entries) if changed else []
    # Nothing changed: same version, agreements stay (review of PR #8: saving twice must not
    # make the partner's agreement fail).
    db.flush()
    # Without a link, place or video call it is a draft: nobody agrees to it, not even by saving
    # it twice.
    if complete(setup) and db.get(SetupAgreement, (booking.id, user.id)) is None:
        db.add(SetupAgreement(booking_id=booking.id, student_id=user.id))
    db.commit()
    if changed:
        _tell_both(
            db,
            mailer,
            booking,
            slot,
            user.id,
            first=first,
            draft=not complete(setup),
            entries=entries,
            new=claimed,
            again=again,
            sequence=sequence,
        )
    return setup_out(db, booking, slot, user.id)


def _tell_both(
    db,
    mailer: EmailSender,
    booking: Booking,
    slot: Slot,
    author: int,
    *,
    first: bool,
    draft: bool,
    entries: list[int],
    new: list[int],
    again: list[int],
    sequence: int,
) -> None:
    """FR-37: both get the updated calendar entry; the partner is asked to check and agree (the
    mail CS 2 had planned at this spot, review of PR #8), by the FR-12 deadline while it applies.
    CS 2 may reword setup_changed_mail. ``entries``: who gets the calendar entry (has one, or
    ``new``: marked in save_setup, claim_entries), decided under the lock. ``again``: who had
    declined it (#66); if their mail is not sent, the decline stands."""
    link = calendar.session_link(booking.id)
    # After a change only the author has agreed, so the deadline applies if it is still ahead.
    deadline = agree_by(booking, slot, both_agreed=False, now=utcnow())
    for student in (slot.owner_id, booking.booker_id):
        to = calendar.email_of(db, student)
        item = calendar.entry(db, booking, slot, student)
        if student == author and student not in entries:
            continue  # only a calendar update, and the feed already shows the change
        invite = calendar.invitation(item, to) if student in entries else None
        mail = setup_changed_mail(
            to,
            item.partner,
            slot.start,
            link,
            student == author,
            invite,
            first=first,
            draft=draft,
            agree_by=deadline,
        )
        release(db)  # nothing held while it is counted and sent (db.release)
        sent = session_mail.send(
            mailer,
            mail,
            sender=author,
            kind="invitation",
            booking_id=booking.id,
            own=student == author,
            entry=student in new,
        )
        if student in new and not sent:
            calendar.release_entry(db, booking.id, student, sequence)
        if student in again and not sent:
            calendar.restore_decline(db, booking.id, student, sequence)


@router.post("/bookings/{booking_id}/setup/agree")
def agree(booking_id: int, body: AgreeIn, user: CurrentUser, db: DbSession) -> SetupOut:
    """Agree to the setup the partner proposed, in the version the student saw."""
    booking, slot = active_session(db, booking_id, user.id, lock=True)
    _not_started(slot)
    setup = db.get(BookingSetup, booking.id)
    if setup is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "There is no setup to agree to yet.")
    if abs(setup.updated_at - body.version) > timedelta(microseconds=1):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "The setup has just changed. Check it again, then agree."
        )
    if not complete(setup):
        need = "a meeting link" if setup.online else "a place"
        raise HTTPException(status.HTTP_409_CONFLICT, f"The setup needs {need} first.")
    if db.get(SetupAgreement, (booking.id, user.id)) is None:
        db.add(SetupAgreement(booking_id=booking.id, student_id=user.id))
        db.commit()
    return setup_out(db, booking, slot, user.id)


@router.post("/bookings/{booking_id}/calendar-entry")
def send_entry_again(booking_id: int, user: CurrentUser, db: DbSession, mailer: Mailer) -> SetupOut:
    """#66: the student declined the invitation in their calendar (app/services/replies.py) and
    wants the entry back. Only after a decline, so each mail needs a new signed reply first; with a
    higher SEQUENCE, so the calendar takes it as the newest version. On the limits of the
    student's own mails, like turning invitations on again (session_mail.send, ``resend``); if it
    is not sent, the decline stands and the student is told to try later."""
    booking, slot = active_session(db, booking_id, user.id, lock=True)
    _not_started(slot)
    if not calendar.declined(booking, user.id):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Your calendar entry was not declined; nothing to send."
        )
    booking.calendar_sequence += 1
    sequence = booking.calendar_sequence
    calendar.take_back_declines(booking, [user.id])
    db.commit()
    to = calendar.email_of(db, user.id)
    item = calendar.entry(db, booking, slot, user.id)
    mail = entry_again_mail(to, item.partner, slot.start, calendar.invitation(item, to))
    release(db)  # nothing held while it is counted and sent (db.release)
    sent = session_mail.send(
        mailer, mail, sender=user.id, kind="resend", booking_id=booking.id, own=True
    )
    if not sent:
        calendar.restore_decline(db, booking.id, user.id, sequence)
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "The entry could not be sent right now. Try again later.",
        )
    return setup_out(db, booking, slot, user.id)

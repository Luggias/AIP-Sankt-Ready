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
* Frozen (A12 in docs/threat-model.md, after #54): once both agreed and the session starts within
  24 h (FR-12's deadline), a change no longer replaces the agreed setup. It is stored as a proposal
  (``SetupProposal``) the partner accepts or declines; until then the agreed setup applies, so
  nobody escapes a no-show report or turns a late cancellation into FR-12's free one by changing
  the setup shortly before. Also for bookings made less than 24 h ahead, once both agreed. One open
  change per session, a new one replaces it; it lapses at the start or with a move (#54). Accepted,
  or proposed by the partner exactly as it is open, it becomes the setup both agreed to.

Cancelling a session (FR-10) is in bookings.py.

Not here: the deadline of FR-12 (remind 48 h, cancel 24 h before the start without agreement,
none for bookings made or sessions last moved less than 24 h before, #57). That is BWL 2's
`setup_status`, run by the tick job (app/services/jobs.py, setup_deadlines). The pages only show
it (`agree_by`).

Concurrency: saving and agreeing lock the booking row, so the two students' requests for the
same session run one after the other.
"""

from datetime import datetime, timedelta
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import AwareDatetime
from sqlalchemy import delete, select

from app.api.slots import partner_out
from app.auth import CurrentUser
from app.config import get_settings
from app.db import DbSession, ReleasingRoute, release, utcnow
from app.models import (
    Booking,
    BookingSetup,
    BookingStatus,
    CallJoin,
    Profile,
    SessionProposal,
    SetupAgreement,
    SetupProposal,
    Slot,
    User,
)
from app.schemas import (
    AgreeIn,
    ProposalAnswerIn,
    ProposalOut,
    SetupIn,
    SetupOut,
    SetupProposalOut,
)
from app.services import calendar, rules, session_mail, video_call
from app.services.email import (
    EmailSender,
    entry_again_mail,
    get_email_sender,
    setup_accepted_mail,
    setup_changed_mail,
    setup_changes,
    setup_proposal_mail,
)

router = APIRouter(tags=["setup"], route_class=ReleasingRoute)
Mailer = Annotated[EmailSender, Depends(get_email_sender)]

NOT_FOUND = "Session not found."
SETUP_FIELDS = ("focus", "online", "location", "video_call", "preparation")
# Like the version of a setup (agree): Postgres keeps microseconds, the browser may round.
SAME_VERSION = timedelta(microseconds=1)
CHANGE_GONE = "This change is no longer open: accepted, declined, withdrawn or lapsed meanwhile."
CHANGE_CHANGED = "The change has just been replaced. Check it again."
NO_CALL = "The video call in Sankt Ready is not available. Paste a meeting link instead."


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
        partner=partner_out(  # None: deleted (#52); the card until the session ended (#75)
            db.get(Profile, partner_id),
            student_id=partner_id,
            ended=booking.ended_at is not None
            or slot.start + timedelta(minutes=slot.duration_minutes) <= now,
        ),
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
        proposal=proposal_out(open_proposal(db, booking, slot, now), slot, user_id),
        agreed_cancel_points=agreed_cancel_points(slot, now),
        ended_at=booking.ended_at,
        ended_by=(
            None if booking.ended_by is None else "me" if booking.ended_by == user_id else "partner"
        ),
        entry_declined=calendar.declined(booking, user_id),
        setup_frozen=frozen(booking, slot, agreed, now),
        setup_proposal=_setup_proposal_out(open_setup_proposal(db, booking, slot, now), user_id),
    )


def frozen(booking: Booking, slot: Slot, agreed: set[int], now: datetime) -> bool:
    """A12: both agreed and the session starts within 24 h (FR-12's deadline): a change becomes
    a proposal instead of replacing the agreed setup (see the top)."""
    both = {slot.owner_id, booking.booker_id} <= agreed
    return both and now >= slot.start - rules.CANCEL_BEFORE


def open_setup_proposal(db, booking: Booking, slot: Slot, now: datetime) -> SetupProposal | None:
    """A12: the open change to the frozen setup, until the start (the setup is fixed from then)."""
    proposal = db.get(SetupProposal, booking.id)
    return proposal if proposal is not None and now < slot.start else None


def _setup_proposal_out(proposal: SetupProposal | None, user_id: int) -> SetupProposalOut | None:
    if proposal is None:
        return None
    return SetupProposalOut(
        **{key: getattr(proposal, key) for key in SETUP_FIELDS},
        by_me=proposal.proposer_id == user_id,
        created_at=proposal.created_at,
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


def proposal_out(proposal: SessionProposal | None, slot: Slot, user_id: int) -> ProposalOut | None:
    """#54, as one of the two sees it; also in the overview (feedback of Lukas, 8.12.2026)."""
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
    deadline = rules.setup_deadline(booking.created_at, slot.start, booking.moved_at)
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
        raise HTTPException(status.HTTP_409_CONFLICT, NO_CALL)
    fields = body.model_dump()
    changed = setup is None or any(getattr(setup, key) != value for key, value in fields.items())
    now = utcnow()
    agreed = set(
        db.scalars(select(SetupAgreement.student_id).where(SetupAgreement.booking_id == booking.id))
    )
    if setup is not None and changed and frozen(booking, slot, agreed, now):
        return _propose_change(db, mailer, booking, slot, setup, fields, user.id, now)
    if setup is None:
        setup = BookingSetup(booking_id=booking.id, **fields, updated_at=now)
        db.add(setup)
    elif changed:
        if setup.video_call and not fields["video_call"]:
            drop_call_joins(db, booking.id)
        for key, value in fields.items():
            setattr(setup, key, value)
        setup.updated_at = now  # a new version: who agreed before has to agree again
        db.execute(delete(SetupAgreement).where(SetupAgreement.booking_id == booking.id))
        # No change waits here: one waits only while frozen, and a move drops it (#54, review of
        # #62 by CS 2); accepting it deletes it.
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


def _propose_change(
    db,
    mailer: EmailSender,
    booking: Booking,
    slot: Slot,
    setup: BookingSetup,
    fields: dict,
    user_id: int,
    now: datetime,
) -> SetupOut:
    """A12: the setup is frozen, so the change waits for the partner (see the top). It replaces
    an open change of either student; the partner's own, their mail says so (re-review of #62 by
    CS 2). The same change again sends no second mail. The same
    change as the partner's open one accepts it (review of #62 by CS 2): replacing it would ask
    the partner to accept their own change."""
    if not (fields["location"] or fields["video_call"]):
        need = "a meeting link" if fields["online"] else "a place"
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"The change needs {need}.")
    proposal = db.get(SetupProposal, booking.id)
    same = proposal is not None and all(getattr(proposal, k) == v for k, v in fields.items())
    if same and proposal.proposer_id == user_id:
        return setup_out(db, booking, slot, user_id)
    if same:  # still open: the setup is frozen, so the session has not started (save_setup)
        return _apply_change(db, mailer, booking, slot, setup, proposal, user_id, now)
    partner_id = booking.booker_id if user_id == slot.owner_id else slot.owner_id
    # the partner's own open change goes: the mail says so (re-review of #62 by CS 2)
    replaces = proposal is not None and proposal.proposer_id == partner_id
    if proposal is None:  # changed in place, not deleted and added (as in session_changes.py)
        proposal = SetupProposal(booking_id=booking.id)
        db.add(proposal)
    for key, value in fields.items():
        setattr(proposal, key, value)
    proposal.proposer_id = user_id
    proposal.created_at = now
    changes = setup_changes(setup, proposal)  # what the mail lists, before the commit expires them
    db.commit()

    mail = setup_proposal_mail(
        calendar.email_of(db, partner_id),
        db.get(Profile, user_id).name,
        slot.start,
        calendar.session_link(booking.id),
        changes,
        replaces=replaces,
    )
    release(db)  # nothing held while it is counted and sent (db.release)
    session_mail.send(mailer, mail, sender=user_id, kind="invitation", booking_id=booking.id)
    return setup_out(db, booking, slot, user_id)


@router.delete("/bookings/{booking_id}/setup/proposal")
def drop_setup_proposal(
    booking_id: int,
    created_at: Annotated[AwareDatetime, Query()],
    user: CurrentUser,
    db: DbSession,
) -> SetupOut:
    """A12: decline the partner's change to the frozen setup or withdraw one's own, in the
    version seen. The agreed setup stays, and nobody gets a mail. A change no longer open
    (accepted, declined, withdrawn or lapsed meanwhile) is 409 as for accepting it, so the page
    can say why it went (review of #62 by CS 2)."""
    booking, slot = active_session(db, booking_id, user.id, lock=True)
    proposal = open_setup_proposal(db, booking, slot, utcnow())
    if proposal is None:
        raise HTTPException(status.HTTP_409_CONFLICT, CHANGE_GONE)
    if abs(proposal.created_at - created_at) > SAME_VERSION:
        raise HTTPException(status.HTTP_409_CONFLICT, CHANGE_CHANGED)
    db.delete(proposal)
    db.commit()
    return setup_out(db, booking, slot, user.id)


@router.post("/bookings/{booking_id}/setup/proposal/accept")
def accept_setup_proposal(
    booking_id: int, body: ProposalAnswerIn, user: CurrentUser, db: DbSession, mailer: Mailer
) -> SetupOut:
    """A12: accept the partner's change to the frozen setup, in the version seen. It becomes the
    setup, agreed by both; both get the updated calendar entry (FR-37)."""
    now = utcnow()
    booking, slot = active_session(db, booking_id, user.id, lock=True)
    _not_started(slot)
    proposal = open_setup_proposal(db, booking, slot, now)
    if proposal is None:
        raise HTTPException(status.HTTP_409_CONFLICT, CHANGE_GONE)
    if abs(proposal.created_at - body.created_at) > SAME_VERSION:
        raise HTTPException(status.HTTP_409_CONFLICT, CHANGE_CHANGED)
    proposer = proposal.proposer_id
    if proposer == user.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "Your partner has to accept your change.")
    setup = db.get(BookingSetup, booking.id)
    if setup is None:  # a change is only proposed to a saved setup (save_setup)
        raise HTTPException(status.HTTP_409_CONFLICT, CHANGE_GONE)
    if proposal.video_call and not setup.video_call and not get_settings().video_call_enabled:
        raise HTTPException(status.HTTP_409_CONFLICT, NO_CALL)
    return _apply_change(db, mailer, booking, slot, setup, proposal, user.id, now)


def drop_call_joins(db, booking_id: int) -> None:
    """A12 (review of #62 by CS 2): who got a token for the video call before it was dropped from
    the setup, or before the session moved (#54), did not join the call that counts now; a later
    token is kept again (call.py)."""
    db.execute(delete(CallJoin).where(CallJoin.booking_id == booking_id))


def _apply_change(
    db,
    mailer: EmailSender,
    booking: Booking,
    slot: Slot,
    setup: BookingSetup,
    proposal: SetupProposal,
    user_id: int,
    now: datetime,
) -> SetupOut:
    """A12: the partner's change to the frozen setup becomes the setup, agreed by both; both get
    the updated calendar entry (FR-37). Under the lock of the booking, checked by the caller."""
    proposer = proposal.proposer_id
    if setup.video_call and not proposal.video_call:
        drop_call_joins(db, booking.id)
    for key in SETUP_FIELDS:
        setattr(setup, key, getattr(proposal, key))
    setup.updated_at = now  # a new version, agreed by both right away
    db.execute(delete(SetupAgreement).where(SetupAgreement.booking_id == booking.id))
    db.flush()
    db.add_all(SetupAgreement(booking_id=booking.id, student_id=s) for s in (proposer, user_id))
    db.delete(proposal)
    booking.calendar_sequence += 1  # FR-37: the calendars take the new version
    students = (slot.owner_id, booking.booker_id)
    claimed = calendar.claim_entries(db, booking, students)
    sequence = booking.calendar_sequence
    entries = [s for s in students if calendar.has_entry(booking, s)]  # under the lock
    # #66: the update brings a declined entry back, like a setup change (save_setup)
    again = calendar.take_back_declines(booking, entries)
    db.commit()

    link = calendar.session_link(booking.id)
    for student in (proposer, user_id):  # who proposed it first
        if student == user_id and student not in entries:
            continue  # accepted it on the page; the feed shows the new setup by itself
        to = calendar.email_of(db, student)
        item = calendar.entry(db, booking, slot, student)
        invite = calendar.invitation(item, to) if student in entries else None
        mail = setup_accepted_mail(to, item.partner, slot.start, link, student == user_id, invite)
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
    return setup_out(db, booking, slot, user_id)

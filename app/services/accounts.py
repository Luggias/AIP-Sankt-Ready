"""Deleting an account (#52, weekly of 2.12.2026, CS 2): what goes, what stays, and the points.

What goes: the profile, the calendar data, the logins and reset links, the notices, the open
proposals, the time of a block at Brevo (mail_blocks.py), the PDFs it added to sessions (#55;
decision Lukas 8.12.2026: at once, not after the 7 days), the ratings received (a no-show report
stays without its text: it decides with BWL 3's option D whether a mutual report frees a point, also
the partner's; decision Lukas 8.12.2026) and the address and password. What stays without personal
data: the row in users (slots, bookings, ratings and points point to it), the past sessions in the
partner's history and the ratings given, shown as «Deleted account».

Points: a deleted account does not get rid of them. While they count (FR-30), a suspension runs,
or a no-show can still be reported against it (until RATING_WINDOW after its last session;
decision Lukas: the partner can still report one), an HMAC of the address stays (KeptPoints).
Registering the address again in that time moves the points to the new account (``restore``);
a no-show reported later goes to it as well (``owner_of_points``). The tick deletes the rows of an
address once nothing of them can count any more and no account of the address lives (``drop_kept``):
the blacklist page of the new account names the partners of the old sessions through them
(``former_ids``, review of #73 by CS 1; decision Lukas 8.12.2026). The HMAC then belongs to an
address that is registered anyway.

An address deleted more than once (security review of #52): every deleted account of it that
still counts, or that follows an earlier one still kept, has its row, and ``restore`` takes the
points of all of them. So signing up, deleting and signing up again loses no point on the way.
"""

import hashlib
import hmac
from datetime import datetime, timedelta

from sqlalchemy import delete, or_, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (
    AuthSession,
    AvailabilityWindow,
    Booking,
    BookingStatus,
    BusyTime,
    CalendarSettings,
    CalendarSource,
    KeptPoints,
    PartnerMessage,
    PasswordResetToken,
    PendingNotice,
    Point,
    Profile,
    Rating,
    SessionFile,
    SessionProposal,
    SetupProposal,
    Slot,
    SuspensionNotice,
    User,
)
from app.services import rules
from domain.ratings_blacklist import RATING_WINDOW

DELETED_NAME = "Deleted account"


def email_key(email: str) -> str:
    """An HMAC with the server's key, not a plain SHA-256: HSG addresses are easy to guess
    (firstname.lastname@student.unisg.ch), and a hash of each guess would find them. Without a
    «+tag»: the HSG mail delivers first.last+x@ to first.last@ (security review of #52). A new
    SECRET_KEY forgets the kept points (docs/runbook.md)."""
    key = hmac.new(get_settings().secret_key.encode(), b"kept-points", hashlib.sha256).digest()
    local, _, domain = email.strip().lower().partition("@")
    canonical = f"{local.split('+', 1)[0]}@{domain}"
    return hmac.new(key, canonical.encode(), hashlib.sha256).hexdigest()


def _last_session_end(db: Session, user_id: int) -> datetime | None:
    """The scheduled end of the latest active session the account took part in: the window to
    report a no-show counts from it, also for a session ended early (#54; validate_rating). In
    Python, since SQLite (tests) has no interval arithmetic."""
    rows = db.execute(
        select(Slot.start, Slot.duration_minutes)
        .join(Booking, Booking.slot_id == Slot.id)
        .where(
            Booking.status == BookingStatus.ACTIVE,
            or_(Booking.booker_id == user_id, Slot.owner_id == user_id),
        )
    ).all()
    ends = [start + timedelta(minutes=minutes) for start, minutes in rows]
    return max(ends, default=None)


def _still_counts(db: Session, user_id: int, now: datetime) -> bool:
    """Points that count, a running suspension, or a session whose partner can still report a
    no-show (FR-26 within RATING_WINDOW, decision Lukas 8.12.2026)."""
    status = rules.status_of(db, user_id, now)
    if status.points > 0 or status.suspended_until is not None:
        return True
    last = _last_session_end(db, user_id)
    return last is not None and now <= last + RATING_WINDOW  # the boundary included


def withdraw_free_slots(db: Session, uid: int, now: datetime) -> None:
    """Free slots: withdrawn like a slot whose owner cancelled (FR-4: soft delete, bookings refer
    to slots); slots with a session stay for the partner's history. The deletion does it first,
    so nobody books one while the coming sessions are cancelled (review of #73 by CS 1)."""
    booked = select(Booking.slot_id).where(Booking.status == BookingStatus.ACTIVE)
    db.execute(
        update(Slot)
        .where(Slot.owner_id == uid, Slot.deleted_at.is_(None), Slot.id.not_in(booked))
        .values(deleted_at=now)
    )


def _delete_messages(db: Session, uid: int) -> None:
    """#91: the messages of both, so nothing of the two is left with «Deleted account». Locked by
    id first: two partners who delete their accounts at the same moment delete the same rows, and
    in two orders that was a deadlock (reviews of #91)."""
    own = or_(PartnerMessage.sender_id == uid, PartnerMessage.recipient_id == uid)
    db.execute(select(PartnerMessage.id).where(own).order_by(PartnerMessage.id).with_for_update())
    db.execute(delete(PartnerMessage).where(own))


def erase(db: Session, user: User, now: datetime) -> None:
    """Everything of the account except what others still need. The caller cancelled the coming
    sessions first (FR-10, with mail and point) and commits."""
    uid = user.id
    for model, column in [
        (Profile, Profile.student_id),
        (CalendarSettings, CalendarSettings.student_id),
        (CalendarSource, CalendarSource.student_id),
        (BusyTime, BusyTime.student_id),
        (AvailabilityWindow, AvailabilityWindow.student_id),
        (AuthSession, AuthSession.user_id),
        (PasswordResetToken, PasswordResetToken.user_id),
        (PendingNotice, PendingNotice.student_id),
        (SuspensionNotice, SuspensionNotice.student_id),
        (SessionProposal, SessionProposal.proposer_id),
        (SetupProposal, SetupProposal.proposer_id),
        (SessionFile, SessionFile.uploader_id),  # #55: also those of past sessions
    ]:
        db.execute(delete(model).where(column == uid))
    _delete_messages(db, uid)
    withdraw_free_slots(db, uid, now)  # again: the caller did it, this keeps erase whole
    # ratings received: emptied, not deleted (code review of #52): the row says the partner rated
    # this session (FR-14, one rating each), so no no-show can follow a rating. Scores, text and
    # track go; a no-show report keeps its flag (see the top).
    db.execute(
        update(Rating)
        .where(Rating.rated_id == uid)
        .values(
            punctuality=None,
            engagement=None,
            preparation=None,
            performance=None,
            feedback="",
            sub_feedback={},
            track=None,
        )
    )
    if user.email:
        key = email_key(user.email)
        earlier = db.scalar(select(KeptPoints.user_id).where(KeptPoints.email_key == key).limit(1))
        # also without points of its own: a no-show against an earlier account of the address
        # may still come and goes to this one (owner_of_points)
        if earlier is not None or _still_counts(db, uid, now):
            db.add(KeptPoints(email_key=key, user_id=uid))
    user.email = None
    user.password_hash = None
    user.call_notice_at = None
    user.mail_blocked_at = None
    user.deleted_at = now


def restore(db: Session, new_user: User) -> int:
    """At the confirmation of a new account: the points of a deleted account of the same address
    come back, and with them a running suspension (rules.status_of computes it from the points).
    Returns how many."""
    kept = db.scalars(
        select(KeptPoints).where(KeptPoints.email_key == email_key(new_user.email or ""))
    ).all()
    if not kept:
        return 0
    moved = db.execute(
        update(Point)
        .where(Point.student_id.in_([k.user_id for k in kept]))
        .values(student_id=new_user.id)
    ).rowcount
    for row in kept:
        row.successor_id = new_user.id
    return moved


def owner_of_points(db: Session, student_id: int) -> int:
    """Who gets a point for this student: a deleted account whose address registered again
    passes it to the new one (a no-show reported after the deletion)."""
    successor = db.scalar(select(KeptPoints.successor_id).where(KeptPoints.user_id == student_id))
    return successor or student_id


def former_ids(db: Session, student_id: int) -> set[int]:
    """The deleted accounts of the same address whose points came to this one (restore): their
    sessions are the student's own too, e.g. on the blacklist page (review of #73 by CS 1)."""
    return set(db.scalars(select(KeptPoints.user_id).where(KeptPoints.successor_id == student_id)))


def is_deleted(db: Session, student_id: int) -> bool:
    return db.scalar(select(User.deleted_at).where(User.id == student_id)) is not None


def drop_kept(db: Session, now: datetime) -> dict[str, int]:
    """Tick job: the HMAC goes once the points of no deleted account of the address count any
    more, no no-show can be reported against any of them, and the address has no account that
    lives (a successor not deleted: its blacklist page needs the rows, former_ids). The rows of one
    address go together, since a late no-show against the first goes to the next
    (owner_of_points). After that nothing is kept of the address."""
    living = select(User.id).where(User.deleted_at.is_(None))
    by_key: dict[str, list[int]] = {}
    alive: set[str] = set()
    for kept in db.scalars(select(KeptPoints)):
        by_key.setdefault(kept.email_key, []).append(kept.user_id)
    for key in db.scalars(select(KeptPoints.email_key).where(KeptPoints.successor_id.in_(living))):
        alive.add(key)
    gone = [
        key
        for key, users in by_key.items()
        if key not in alive and not any(_still_counts(db, user_id, now) for user_id in users)
    ]
    if gone:
        db.execute(delete(KeptPoints).where(KeptPoints.email_key.in_(gone)))
    db.commit()
    return {"kept_points": len(gone)}

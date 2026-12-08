"""Deleting an account (#52, weekly of 2.12.2026, CS 2): what goes, what stays, and the points.

What goes: the profile, the calendar data, the logins and reset links, the notices, the open
proposals, the ratings received (a no-show report stays without its text: it decides with BWL 3's
option D whether a mutual report frees a point, also the partner's; decision Lukas 8.12.2026) and
the address and password. What stays without personal data: the row in users (slots, bookings,
ratings and points point to it), the past sessions in the partner's history and the ratings given,
shown as «Deleted account».

Points: a deleted account does not get rid of them. While they count (FR-30), a suspension runs,
or a no-show can still be reported against it (until RATING_WINDOW after its last session;
decision Lukas: the partner can still report one), an HMAC of the address stays (KeptPoints).
Registering the address again in that time moves the points to the new account (``restore``);
a no-show reported later goes to it as well (``owner_of_points``). The tick deletes the row once
nothing can count any more (``drop_kept``).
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
    PasswordResetToken,
    PendingNotice,
    Point,
    Profile,
    Rating,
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
    (firstname.lastname@student.unisg.ch), and a hash of each guess would find them."""
    key = hmac.new(get_settings().secret_key.encode(), b"kept-points", hashlib.sha256).digest()
    return hmac.new(key, email.strip().lower().encode(), hashlib.sha256).hexdigest()


def _last_session_end(db: Session, user_id: int) -> datetime | None:
    """The end of the latest active session the account took part in; in Python, since a session
    ended early (#54) has another end, and SQLite (tests) has no interval arithmetic."""
    rows = db.execute(
        select(Slot.start, Slot.duration_minutes, Booking.ended_at)
        .join(Booking, Booking.slot_id == Slot.id)
        .where(
            Booking.status == BookingStatus.ACTIVE,
            or_(Booking.booker_id == user_id, Slot.owner_id == user_id),
        )
    ).all()
    ends = [ended_at or start + timedelta(minutes=minutes) for start, minutes, ended_at in rows]
    return max(ends, default=None)


def _still_counts(db: Session, user_id: int, now: datetime) -> bool:
    """Points that count, a running suspension, or a session whose partner can still report a
    no-show (FR-26 within RATING_WINDOW, decision Lukas 8.12.2026)."""
    status = rules.status_of(db, user_id, now)
    if status.points > 0 or status.suspended_until is not None:
        return True
    last = _last_session_end(db, user_id)
    return last is not None and now < last + RATING_WINDOW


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
    ]:
        db.execute(delete(model).where(column == uid))
    # free slots: withdrawn like a slot whose owner cancelled (FR-4: soft delete, bookings refer
    # to slots); slots with a session stay for the partner's history
    booked = select(Booking.slot_id).where(Booking.status == BookingStatus.ACTIVE)
    db.execute(
        update(Slot)
        .where(Slot.owner_id == uid, Slot.deleted_at.is_(None), Slot.id.not_in(booked))
        .values(deleted_at=now)
    )
    # ratings received: gone; a no-show report stays without its text (see the top)
    db.execute(delete(Rating).where(Rating.rated_id == uid, Rating.no_show.is_(False)))
    db.execute(update(Rating).where(Rating.rated_id == uid).values(feedback="", sub_feedback={}))
    if _still_counts(db, uid, now) and user.email:
        db.add(KeptPoints(email_key=email_key(user.email), user_id=uid))
    user.email = None
    user.password_hash = None
    user.call_notice_at = None
    user.deleted_at = now


def restore(db: Session, new_user: User) -> int:
    """At the confirmation of a new account: the points of a deleted account of the same address
    come back, and with them a running suspension (rules.status_of computes it from the points).
    Returns how many."""
    kept = db.scalar(
        select(KeptPoints).where(KeptPoints.email_key == email_key(new_user.email or ""))
    )
    if kept is None:
        return 0
    moved = db.execute(
        update(Point).where(Point.student_id == kept.user_id).values(student_id=new_user.id)
    ).rowcount
    kept.successor_id = new_user.id
    return moved


def owner_of_points(db: Session, student_id: int) -> int:
    """Who gets a point for this student: a deleted account whose address registered again
    passes it to the new one (a no-show reported after the deletion)."""
    successor = db.scalar(select(KeptPoints.successor_id).where(KeptPoints.user_id == student_id))
    return successor or student_id


def is_deleted(db: Session, student_id: int) -> bool:
    return db.scalar(select(User.deleted_at).where(User.id == student_id)) is not None


def drop_kept(db: Session, now: datetime) -> dict[str, int]:
    """Tick job: the HMAC goes once the deleted account's points no longer count and no no-show
    can be reported against it any more; after that nothing is kept of the address."""
    gone = [
        kept.email_key
        for kept in db.scalars(select(KeptPoints))
        if not _still_counts(db, kept.user_id, now)
    ]
    if gone:
        db.execute(delete(KeptPoints).where(KeptPoints.email_key.in_(gone)))
    db.commit()
    return {"kept_points": len(gone)}

"""Background jobs, run by ``POST /internal/tick`` every 10 minutes (Azure Container Apps Job).

Every job must be safe to run twice or late: it only looks at the current state and ``now``.
"""

import logging
from collections.abc import Callable
from datetime import datetime
from functools import partial

from sqlalchemy import delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.setup import has_teams_meeting
from app.config import get_settings
from app.models import (
    AuthSession,
    Booking,
    BookingSetup,
    BookingStatus,
    CancelReason,
    PasswordResetToken,
    PendingRegistration,
    Profile,
    SetupAgreement,
    Slot,
    SuspensionNotice,
    User,
)
from app.repositories import to_domain_slot
from app.services import rules
from app.services.email import (
    EmailSender,
    Mail,
    partner_suspended_mail,
    setup_cancelled_mail,
    setup_reminder_mail,
    suspended_cancelled_mail,
    suspension_lifted_mail,
)
from domain import types as d
from domain.booking_rules import SetupStatus

log = logging.getLogger(__name__)

# FR-27: tries of the mail «Your suspension has ended», one per tick (review of PR #28 by CS 1).
MAX_LIFTED_MAIL_TRIES = 3


def delete_expired(db: Session, now: datetime) -> dict[str, int]:
    """FR-23: profiles whose confirmation link was not clicked within 24 h are deleted.
    Expired login sessions and reset links go as well (they are useless and hold hashes)."""
    counts = {}
    for name, model in [
        ("pending_registrations", PendingRegistration),
        ("auth_sessions", AuthSession),
        ("password_reset_tokens", PasswordResetToken),
    ]:
        result = db.execute(delete(model).where(model.expires_at <= now))
        counts[name] = result.rowcount
    db.commit()
    return counts


def setup_deadlines(db: Session, now: datetime, mailer: EmailSender) -> dict[str, int]:
    """FR-12: sessions starting within 48 h whose setup both have not agreed to yet. BWL 2's
    setup_status decides: REMIND -> one mail to both (once), CANCEL -> the booking is cancelled
    without points and both are told. Bookings made less than 24 h before the start have no
    deadline (Session 2).

    Only a booking whose reminder went out is cancelled (review of PR #8): if the job did not run
    in the 24 hours before the deadline (an outage, or bookings older than the job), nobody was
    told of the deadline, so the booking stays, like one made shortly before the start.

    Each booking is locked while it is decided, like saving and agreeing to a setup (setup.py),
    so an agreement in the same moment either counts or comes after the cancellation.
    """
    counts = {"setup_reminders": 0, "setup_cancellations": 0}
    soon = (
        select(Booking.id)
        .join(Slot, Slot.id == Booking.slot_id)
        .where(
            Booking.status == BookingStatus.ACTIVE,
            Slot.start > now,
            Slot.start <= now + rules.REMIND_BEFORE,
        )
    )
    for booking_id in db.scalars(soon).all():
        row = db.execute(
            select(Booking, Slot)
            .join(Slot, Slot.id == Booking.slot_id)
            .where(Booking.id == booking_id, Booking.status == BookingStatus.ACTIVE)
            .with_for_update(of=Booking)
        ).first()
        if row is None:  # cancelled in the meantime
            db.rollback()
            continue
        booking, slot = row
        agreed = db.scalars(
            select(SetupAgreement.student_id).where(SetupAgreement.booking_id == booking.id)
        )
        decision = rules.setup_status(
            d.Booking(
                booking_id=booking.id,
                slot=to_domain_slot(slot, booked=True),
                booker_id=booking.booker_id,
                agreed=frozenset(agreed),
                booked_at=booking.created_at,
            ),
            now,
        )
        if decision == SetupStatus.CANCEL and booking.setup_reminded_at is not None:
            booking.status = BookingStatus.CANCELLED
            booking.cancelled_at = now
            booking.cancel_reason = CancelReason.SETUP_TIMEOUT  # FR-12: no points
            db.commit()
            _tell_both(db, mailer, booking, slot, setup_cancelled_mail)
            counts["setup_cancellations"] += 1
        elif decision == SetupStatus.REMIND and booking.setup_reminded_at is None:
            booking.setup_reminded_at = now
            db.commit()
            link = f"{get_settings().app_base_url.rstrip('/')}/sessions/{booking.id}"
            _tell_both(db, mailer, booking, slot, partial(setup_reminder_mail, link=link))
            counts["setup_reminders"] += 1
        else:
            db.rollback()  # release the lock
    return counts


def suspension_cancellations(
    db: Session, now: datetime, mailer: EmailSender, until: dict[int, datetime] | None = None
) -> dict[str, int]:
    """FR-29: the future sessions of a suspended student are cancelled, without points for anyone
    (CancelReason.SUSPENSION). Both are told: the suspended student with the end of the
    suspension, the other only that the session does not take place. A slot of the suspended
    student is withdrawn; a slot they booked is free again for others.

    Runs in every tick, so a suspension from a late cancellation (FR-10) reaches the bookings
    within 10 minutes. Each booking is locked while it is decided, like in setup_deadlines.
    ``until``: rules.suspensions, computed once by the tick for this job and suspension_lifted
    (review of PR #28 by CS 1).
    """
    counts = {"suspension_cancellations": 0}
    if until is None:
        until = rules.suspensions(db, now)
    if not until:
        return counts
    due = (
        select(Booking.id)
        .join(Slot, Slot.id == Booking.slot_id)
        .where(
            Booking.status == BookingStatus.ACTIVE,
            Slot.start > now,
            or_(Booking.booker_id.in_(until), Slot.owner_id.in_(until)),
        )
    )
    for booking_id in db.scalars(due).all():
        row = db.execute(
            select(Booking, Slot)
            .join(Slot, Slot.id == Booking.slot_id)
            .where(Booking.id == booking_id, Booking.status == BookingStatus.ACTIVE)
            .with_for_update(of=Booking)
        ).first()
        if row is None:  # cancelled in the meantime
            db.rollback()
            continue
        booking, slot = row
        booking.status = BookingStatus.CANCELLED
        booking.cancelled_at = now
        booking.cancel_reason = CancelReason.SUSPENSION  # FR-29: no points for anyone
        if slot.owner_id in until:
            slot.deleted_at = now  # withdrawn, like when the owner cancels (FR-10)
        teams = has_teams_meeting(db.get(BookingSetup, booking.id))
        db.commit()
        _tell_about_suspension(db, mailer, booking, slot, until, teams)
        counts["suspension_cancellations"] += 1
    return counts


def _tell_about_suspension(
    db: Session,
    mailer: EmailSender,
    booking: Booking,
    slot: Slot,
    until: dict[int, datetime],
    teams: bool,
) -> None:
    pair = [(booking.booker_id, slot.owner_id), (slot.owner_id, booking.booker_id)]
    for student_id, partner_id in pair:
        email = db.scalar(select(User.email).where(User.id == student_id))
        partner = db.get(Profile, partner_id)
        name = partner.name if partner else "your partner"
        if student_id in until:
            mail = suspended_cancelled_mail(email, name, slot.start, until[student_id])
        else:
            mail = partner_suspended_mail(
                email, name, slot.start, slot_open=student_id == slot.owner_id, teams=teams
            )
        try:
            mailer.send(mail)
        except Exception:
            log.exception("Sending %r for booking %s failed", mail.subject, booking.id)


def _tell_both(
    db: Session,
    mailer: EmailSender,
    booking: Booking,
    slot: Slot,
    template: Callable[..., Mail],
) -> None:
    """One mail to each student, from ``template(to, partner, start)``. A failed mail is logged and
    does not stop the other jobs: the booking is already decided, and the overview shows it."""
    pair = [(booking.booker_id, slot.owner_id), (slot.owner_id, booking.booker_id)]
    for student_id, partner_id in pair:
        email = db.scalar(select(User.email).where(User.id == student_id))
        partner = db.get(Profile, partner_id)
        mail = template(email, partner.name if partner else "your partner", slot.start)
        try:
            mailer.send(mail)
        except Exception:
            log.exception("Sending %r for booking %s failed", mail.subject, booking.id)


def suspension_lifted(
    db: Session, now: datetime, mailer: EmailSender, until: dict[int, datetime] | None = None
) -> dict[str, int]:
    """FR-27: when a suspension ends, the student gets one mail. Suspensions are computed, not
    stored (rules.suspensions), so each tick first notes who is suspended and until when
    (SuspensionNotice), then mails everyone noted who is no longer suspended. That also covers a
    suspension that ends early because a late report made a no-show mutual (option D), and a
    tick that did not run: the mail comes with the next one. A new suspension after one that
    ended starts a new notice.

    The blacklist page promises this mail, so it is marked as sent only after it went out
    (review of PR #28 by CS 1): a failed try comes back in the next tick, at most
    MAX_LIFTED_MAIL_TRIES times. The notice stays locked while the mail is sent, so two ticks at
    the same moment send it once. ``until``: as in suspension_cancellations."""
    counts = {"suspension_lifted_mails": 0}
    if until is None:
        until = rules.suspensions(db, now)
    # Only the notices this tick needs, not every one ever sent (review of PR #28 by CS 1).
    notices = {
        n.student_id: n
        for n in db.scalars(
            select(SuspensionNotice).where(
                or_(
                    SuspensionNotice.lifted_mail_at.is_(None),
                    SuspensionNotice.student_id.in_(until),
                )
            )
        )
    }
    for student_id, end in until.items():
        notice = notices.get(student_id)
        if notice is None:
            db.add(SuspensionNotice(student_id=student_id, until=end))
        elif notice.lifted_mail_at is not None or notice.until != end:
            notice.until, notice.lifted_mail_at = end, None  # a new or recomputed suspension
            notice.lifted_mail_tries = 0
    try:
        db.commit()
    except IntegrityError:  # another tick noted the same student a moment ago: the next tick
        db.rollback()  # sees both and goes on (code review of package G)
        return counts

    for student_id, notice in notices.items():
        if (
            student_id in until
            or notice.lifted_mail_at is not None
            or notice.lifted_mail_tries >= MAX_LIFTED_MAIL_TRIES
        ):
            continue
        locked = db.scalar(
            select(SuspensionNotice)
            .where(
                SuspensionNotice.student_id == student_id,
                SuspensionNotice.lifted_mail_at.is_(None),
                SuspensionNotice.lifted_mail_tries < MAX_LIFTED_MAIL_TRIES,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if locked is None:  # sent by another tick in the meantime
            db.rollback()
            continue
        email = db.scalar(select(User.email).where(User.id == student_id))
        link = f"{get_settings().app_base_url.rstrip('/')}/blacklist"
        try:
            mailer.send(suspension_lifted_mail(email, link))
        except Exception:
            locked.lifted_mail_tries += 1
            db.commit()  # releases the lock; the next tick tries again
            log.exception(
                "Sending the end of the suspension to student %s failed (try %s of %s)",
                student_id,
                locked.lifted_mail_tries,
                MAX_LIFTED_MAIL_TRIES,
            )
            continue
        locked.lifted_mail_at = now
        db.commit()
        counts["suspension_lifted_mails"] += 1
    return counts

    for student_id, notice in notices.items():
        if student_id in until or notice.lifted_mail_at is not None:
            continue
        locked = db.scalar(
            select(SuspensionNotice)
            .where(
                SuspensionNotice.student_id == student_id,
                SuspensionNotice.lifted_mail_at.is_(None),
            )
            .with_for_update()
        )
        if locked is None:  # sent by another tick in the meantime
            db.rollback()
            continue
        locked.lifted_mail_at = now
        db.commit()
        email = db.scalar(select(User.email).where(User.id == student_id))
        link = f"{get_settings().app_base_url.rstrip('/')}/blacklist"
        try:
            mailer.send(suspension_lifted_mail(email, link))
        except Exception:  # not sent again, like the other mails of the tick
            log.exception("Sending the end of the suspension to student %s failed", student_id)
            continue
        counts["suspension_lifted_mails"] += 1
    return counts

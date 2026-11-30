"""Background jobs, run by ``POST /internal/tick`` every 10 minutes (Azure Container Apps Job).

Every job must be safe to run twice or late: it only looks at the current state and ``now``.
"""

import logging
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta
from functools import partial

from sqlalchemy import delete, or_, select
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
    User,
)
from app.repositories import to_domain_slot
from app.services import rate_limit, rules
from app.services.email import (
    EmailSender,
    Mail,
    SessionPlan,
    partner_suspended_mail,
    session_reminder_mail,
    setup_cancelled_mail,
    setup_reminder_mail,
    suspended_cancelled_mail,
)
from domain import types as d
from domain.booking_rules import SetupStatus

log = logging.getLogger(__name__)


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


REMIND_SESSION_BEFORE = timedelta(hours=24)  # FR-9


def session_reminders(db: Session, now: datetime, mailer: EmailSender) -> dict[str, int]:
    """FR-9: both students of an active session get one reminder within the 24 h before its start.
    Runs after setup_deadlines in the tick, so a session that FR-12 cancels at the same moment gets
    no reminder. A booking made less than 24 h before the start gets none (package H, decided
    30.11.2026): it relies on the booking mail of FR-8, which comes with CS 1's #14, so this
    should not ship before #14. If the tick was down, the reminder comes late rather than not at
    all, as long as the session has not started.

    Exactly once: the booking is locked and ``reminded_at`` committed before the mails go out, so
    a tick that runs twice at the same moment sends nothing twice. A mail that fails is logged and
    not sent again (at most once, like the setup reminder of FR-12).

    The mail budget (_reserve) is taken for both mails before the booking is marked: over it,
    the booking stays unmarked and the next tick tries again, as long as the session has not
    started (independent reviews of package H, second round); the earliest sessions go first.
    Right before each mail the booking is read again, so a session cancelled while the first
    mail went out gets no second one.
    """
    counts = {"session_reminders": 0}
    due = (
        select(Booking.id, Booking.created_at, Slot.start)
        .join(Slot, Slot.id == Booking.slot_id)
        .where(
            Booking.status == BookingStatus.ACTIVE,
            Booking.reminded_at.is_(None),
            Slot.start > now,
            Slot.start <= now + REMIND_SESSION_BEFORE,
        )
        .order_by(Slot.start, Booking.id)
    )
    # Booked shortly before the start: never due, so not locked in every tick (code review of
    # package H). Compared here, not in SQL: date arithmetic differs between Postgres and SQLite.
    ids = [
        i for i, booked, start in db.execute(due).all() if start - booked >= REMIND_SESSION_BEFORE
    ]
    for booking_id in ids:
        row = db.execute(
            select(Booking, Slot)
            .join(Slot, Slot.id == Booking.slot_id)
            .where(
                Booking.id == booking_id,
                Booking.status == BookingStatus.ACTIVE,
                Booking.reminded_at.is_(None),
            )
            .with_for_update(of=Booking)
        ).first()
        if row is None:  # cancelled or reminded in the meantime
            db.rollback()
            continue
        booking, slot = row
        if slot.start - booking.created_at < REMIND_SESSION_BEFORE:
            db.rollback()  # booked shortly before the start: no reminder
            continue
        if not _reserve(booking.booker_id, slot.owner_id):
            db.rollback()  # not marked: the next tick tries again
            log.warning("Mail limit reached; reminder for booking %s postponed", booking.id)
            continue
        plan = _plan(db, booking, slot)  # read under the lock (security review of package H)
        booking.reminded_at = now
        db.commit()
        reminder = partial(_reminder, plan=plan, booking_id=booking.id)
        _tell_both(db, _WhileActive(db, mailer, booking.id), booking, slot, reminder)
        counts["session_reminders"] += 1
    return counts


def _reserve(booker_id: int, owner_id: int) -> bool:
    """The two FR-9 mails, counted together and all or nothing: towards Brevo's daily budget
    (mails_total), the share of reminders in it (reminder_mails_total), the reminders of this
    pair of students (reminder_mails_by_pair) and those of the booker, who causes them
    (reminder_mails_by_booker). See rate_limit.py. Not given back if a mail is
    then skipped (_WhileActive): that needs a cancellation within those seconds."""
    pair = "-".join(str(s) for s in sorted((booker_id, owner_id)))
    return rate_limit.try_hit_all(
        (rate_limit.mails_total, "all", 2),
        (rate_limit.reminder_mails_total, "all", 2),
        (rate_limit.reminder_mails_by_pair, pair, 2),
        (rate_limit.reminder_mails_by_booker, str(booker_id), 2),
    )


class _WhileActive:
    """Sends a reminder only while its session is still active: the booking is read again right
    before each mail (security review of package H, second round)."""

    def __init__(self, db: Session, mailer: EmailSender, booking_id: int) -> None:
        self.db, self.mailer, self.booking_id = db, mailer, booking_id

    def send(self, mail: Mail) -> None:
        status = self.db.scalar(select(Booking.status).where(Booking.id == self.booking_id))
        if status is not BookingStatus.ACTIVE:
            log.info("Booking %s cancelled meanwhile; reminder not sent", self.booking_id)
            return
        self.mailer.send(mail)


def _plan(db: Session, booking: Booking, slot: Slot) -> SessionPlan:
    setup = db.get(BookingSetup, booking.id)
    agreed = set(
        db.scalars(select(SetupAgreement.student_id).where(SetupAgreement.booking_id == booking.id))
    )
    plan = SessionPlan(
        format=slot.format.value,
        minutes=slot.duration_minutes,
        agreed=setup is not None and {booking.booker_id, slot.owner_id} <= agreed,
    )
    if not plan.agreed or setup is None:
        return plan
    return replace(
        plan,
        online=setup.online,
        video_call=setup.video_call,
        location=setup.location.strip(),
        focus=setup.focus.strip(),
        preparation=setup.preparation.strip(),
    )


def _reminder(to: str, partner: str, start: datetime, plan: SessionPlan, booking_id: int) -> Mail:
    link = f"{get_settings().app_base_url.rstrip('/')}/sessions/{booking_id}"
    return session_reminder_mail(to, partner, start, plan, link)


def suspension_cancellations(db: Session, now: datetime, mailer: EmailSender) -> dict[str, int]:
    """FR-29: the future sessions of a suspended student are cancelled, without points for anyone
    (CancelReason.SUSPENSION). Both are told: the suspended student with the end of the
    suspension, the other only that the session does not take place. A slot of the suspended
    student is withdrawn; a slot they booked is free again for others.

    Runs in every tick, so a suspension from a late cancellation (FR-10) reaches the bookings
    within 10 minutes. Each booking is locked while it is decided, like in setup_deadlines.
    """
    counts = {"suspension_cancellations": 0}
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

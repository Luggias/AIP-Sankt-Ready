"""Background jobs, run by ``POST /internal/tick`` every 10 minutes (Azure Container Apps Job).

Every job must be safe to run twice or late: it only looks at the current state and ``now``.
"""

import logging
import threading
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta
from functools import partial

from sqlalchemy import Row, delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.setup import has_teams_meeting
from app.config import get_settings
from app.models import (
    AuthSession,
    Booking,
    BookingSetup,
    BookingStatus,
    CalendarSource,
    CancelReason,
    NoticeKind,
    PasswordResetToken,
    PendingNotice,
    PendingRegistration,
    Profile,
    SetupAgreement,
    Slot,
    SuspensionNotice,
    User,
)
from app.repositories import to_domain_slot
from app.services import busy, calendar, rate_limit, rules, session_files, session_mail
from app.services.email import (
    CancelledSession,
    EmailSender,
    FailingCalendar,
    Mail,
    SessionPlan,
    calendar_failing_mail,
    partner_suspended_mail,
    session_reminder_mail,
    setup_cancelled_mail,
    setup_reminder_mail,
    suspended_cancelled_mail,
    suspension_lifted_mail,
    without_entry,
)
from domain import types as d
from domain.booking_rules import SetupStatus

log = logging.getLogger(__name__)

# FR-27: tries of the mail «Your suspension has ended» (review of PR #28 by CS 1), spread out so
# that one outage of the mail service (or its daily quota) does not use them all up (independent
# reviews): three tries cover at least 12 hours.
MAX_LIFTED_MAIL_TRIES = 3
LIFTED_MAIL_RETRY_AFTER = timedelta(hours=6)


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
    without points and both are told. Bookings made less than 36 h before the start have no
    deadline: 24 h (Session 2) plus at least 12 h for the reminder (rules.REMIND_AT_LEAST, below);
    nor sessions moved then (#57, ``moved_at``).

    Only a booking whose reminder went out is cancelled (review of PR #8): if the job did not run
    in the 24 hours before the deadline (an outage, or bookings older than the job), nobody was
    told of the deadline, so the booking stays, like one made shortly before the start. A reminder
    held back by the booker's own limit (deadline_mails_by_booker) is the exception: the booking is
    marked all the same and cancelled at the deadline (third review of PR #35 by CS 2: otherwise a
    booker with more than 5 such bookings a day held the others without a setup until the start).
    The booker caused it and gets no reminder; the student with the slot gets one, so the session
    does not drop without warning (fourth review), and the pages show the deadline to both.

    Each booking is locked while it is decided, like saving and agreeing to a setup (setup.py),
    so an agreement in the same moment either counts or comes after the cancellation. The mails
    of a cancellation are PendingNotices, written with it and sent at the end (_send_notices).
    The reminder is paid without the lock (fourth review of PR #35 by CS 2: counting can wait up
    to 5 s for the pool of the budgets, and saving the setup waited with it); then the booking is
    locked and decided again, and if it needs no reminder any more, the payment is given back.
    So it is if the session moved in between (#54): the payment was for the deadline of the old
    start, and the next tick decides for the new one (review of #61 by CS 2).
    """
    counts = {"setup_reminders": 0, "setup_reminders_to_owner_only": 0, "setup_cancellations": 0}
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
        found = _decide_setup(db, booking_id, now)
        if found is None:  # cancelled in the meantime
            db.rollback()
            continue
        booking, slot, decision = found
        if decision == SetupStatus.CANCEL and booking.setup_reminded_at is not None:
            booking.status = BookingStatus.CANCELLED
            booking.cancelled_at = now
            booking.cancel_reason = CancelReason.SETUP_TIMEOUT  # FR-12: no points
            session_files.drop(db, booking.id)  # #55
            booking.calendar_sequence += 1  # FR-37: the cancellation removes the entry
            for student_id in (booking.booker_id, slot.owner_id):
                db.add(_notice(booking, student_id, NoticeKind.SETUP_CANCELLED))
            db.commit()
            counts["setup_cancellations"] += 1
        elif decision == SetupStatus.REMIND and booking.setup_reminded_at is None:
            if now > slot.start - rules.CANCEL_BEFORE - rules.REMIND_AT_LEAST:
                db.rollback()  # too late for a reminder: no deadline either (rules.py)
                continue
            booker_id, start = booking.booker_id, slot.start
            db.rollback()  # the lock is not held while counting (see above)
            paid = _pay_setup_reminder(booker_id, start)
            if paid is None:
                log.warning(
                    "Mail limit reached; setup reminder for booking %s postponed", booking_id
                )
                continue
            checks, owner_only = paid
            found = _decide_setup(db, booking_id, now)
            if (
                found is None
                or found[1].start != start
                or found[2] != SetupStatus.REMIND
                or found[0].setup_reminded_at is not None
            ):  # moved, agreed, cancelled or reminded in the meantime
                db.rollback()
                for limiter, key, weight, *at in checks:
                    limiter.undo(key, weight, *at)
                continue
            booking, slot, _ = found
            booking.setup_reminded_at = now
            db.commit()
            if owner_only:
                log.warning(
                    "Booker's limit reached; booking %s is reminded to the slot's owner only",
                    booking_id,
                )
            link = f"{get_settings().app_base_url.rstrip('/')}/sessions/{booking.id}"
            reminder = partial(setup_reminder_mail, link=link)
            _remind(db, mailer, booking, slot, reminder, owner_only=owner_only)
            counts["setup_reminders_to_owner_only" if owner_only else "setup_reminders"] += 1
        else:
            db.rollback()  # release the lock
    _send_notices(db, now, mailer, [NoticeKind.SETUP_CANCELLED])
    return counts


def _decide_setup(
    db: Session, booking_id: int, now: datetime
) -> tuple[Booking, Slot, SetupStatus] | None:
    """The active booking locked, with its slot and BWL 2's decision (rules.setup_status); None if
    it was cancelled in the meantime."""
    booking = db.scalar(
        select(Booking)
        .where(Booking.id == booking_id, Booking.status == BookingStatus.ACTIVE)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if booking is None:
        return None
    slot = _slot_of(db, booking)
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
            moved_at=booking.moved_at,  # #57: the deadline counts from the last move
        ),
        now,
    )
    return booking, slot, decision


def _slot_of(db: Session, booking: Booking) -> Slot:
    """The slot of a booking this transaction just locked, read again. A move (#54) changes it
    while holding that lock, but a query that waited for the lock returns the other rows of a
    join as they were when it began (Postgres, Read Committed): the old start (review of #61 by
    CS 2). A new query after the lock sees the move."""
    return db.scalars(
        select(Slot).where(Slot.id == booking.slot_id).execution_options(populate_existing=True)
    ).one()


def _pay_setup_reminder(booker_id: int, start: datetime) -> tuple[list, bool] | None:
    """FR-12: count the reminder of a booking before it is marked; the checks counted, and True if
    only the student with the slot gets it. None: over the budget, the next tick tries again;
    without a reminder there is no cancellation either (setup_deadlines).

    Both mails are counted (review of PR #14 by CS 2, seventh round), also per booker (#32, like
    FR-9), on deadline_mails_by_booker (review of PR #35 by CS 2, rate_limit.py): otherwise a few
    accounts that book many slots and agree on nothing fill the budgets with reminders and
    cancellations. The two cancellations that may follow are paid here as well (second round:
    counted only when they went, on mails_total alone, they used up the mails for urgent
    cancellations and the tick), for the hour of the deadline, when they go (third round,
    rate_limit._count). Over the booker's own limit, the student with the slot is reminded alone,
    on the budgets (fourth round): 1 + 2 instead of 4, and on owner_reminders_by_booker, 5 a day per
    booker (fifth round: else a few accounts took the 30 that FR-12 keeps)."""
    paid_ahead = session_mail.deadline_paid_ahead(start)
    booker = str(booker_id)
    both = [
        (rate_limit.mails_total, "all", 2),
        (rate_limit.session_mails_total, "all", 2),
        (rate_limit.deadline_mails_by_booker, booker, 4),
        *paid_ahead,
    ]
    if rate_limit.try_hit_all(*both):
        return both, False
    if rate_limit.deadline_mails_by_booker.left(booker) >= 4:
        return None  # the budget, not the booker's limit
    owner = [
        (rate_limit.mails_total, "all", 1),
        (rate_limit.session_mails_total, "all", 1),
        (rate_limit.owner_reminders_by_booker, booker, 1),
        *paid_ahead,
    ]
    if rate_limit.try_hit_all(*owner):
        return owner, True
    return None


REMIND_SESSION_BEFORE = timedelta(hours=24)  # FR-9


# FR-9 leaves this many session mails of the day, a quarter of the 120, to booking and setup mails,
# which are not tried again, and to the reminders of FR-12, which are tried again only until 36 h
# before the start; a reminder of FR-9 is, every tick until the start (review after #14; 30
# instead of 40 since #32 lowered the 160, review of PR #35 by CS 2).
KEEP_FOR_OTHERS = 30


def session_reminders(
    db: Session, now: datetime, mailer: EmailSender, until: dict[int, datetime] | None = None
) -> dict[str, int]:
    """FR-9: both students of an active session get one reminder within the 24 h before its start.
    Runs after setup_deadlines in the tick, so a session that FR-12 cancels at the same moment gets
    no reminder. A booking made less than 24 h before the start gets none (package H, decided
    30.11.2026): it normally has the booking mail of FR-8 (session_mail, #14). If the tick was
    down, the reminder comes late rather than not at all, as long as the session has not started.
    ``until``: the suspensions of this tick (internal.tick); a session of a suspended student gets
    no reminder, FR-29 cancels it.

    Exactly once: the booking is locked and ``reminded_at`` committed before the mails go out, so
    a tick that runs twice at the same moment sends nothing twice. A mail that fails is logged and
    not sent again (at most once, like the setup reminder of FR-12).

    The mail budget (_reserve) is taken for both mails before the booking is marked: over it,
    the booking stays unmarked and the next tick tries again, as long as the session has not
    started (independent reviews of package H, second round); the earliest sessions go first.
    Right before each mail the booking is read again, so a session cancelled while the first
    mail went out gets no second one. A session moved (#54) after it was found is checked
    again under the lock: moved later, it is reminded 24 h before its new start, not now with
    "less than 24 hours" (review of #61 by CS 2).
    """
    counts = {"session_reminders": 0}
    if until is None:  # not computed by the tick (internal.tick)
        until = rules.suspensions(db, now)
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
        booking = db.scalar(
            select(Booking)
            .where(
                Booking.id == booking_id,
                Booking.status == BookingStatus.ACTIVE,
                Booking.reminded_at.is_(None),
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if booking is None:  # cancelled or reminded in the meantime
            db.rollback()
            continue
        slot = _slot_of(db, booking)
        if not now < slot.start <= now + REMIND_SESSION_BEFORE:
            db.rollback()  # moved in the meantime (#54): reminded for the new start
            continue
        if slot.start - booking.created_at < REMIND_SESSION_BEFORE:
            db.rollback()  # booked shortly before the start: no reminder
            continue
        if until and {booking.booker_id, slot.owner_id} & until.keys():
            db.rollback()  # suspended in this tick: FR-29 cancels it (security review after #14)
            continue
        if not _reserve(booking.booker_id, slot.owner_id):
            db.rollback()  # not marked: the next tick tries again
            log.warning("Mail limit reached; reminder for booking %s postponed", booking.id)
            continue
        plan = _plan(db, booking, slot)  # read under the lock (security review of package H)
        booking.reminded_at = now
        db.commit()
        reminder = partial(_reminder, plan=plan, booking_id=booking.id)
        _remind(db, _WhileActive(db, mailer, booking.id), booking, slot, reminder)
        counts["session_reminders"] += 1
    return counts


def _reserve(booker_id: int, owner_id: int) -> bool:
    """The two FR-9 mails, counted together and all or nothing: towards Brevo's daily budget
    (mails_total), the session mails in it (session_mails_total, #14, so the 120 + 40 + 25 of the
    200 in rate_limit.py hold), the share of reminders (reminder_mails_total), the reminders of this
    pair of students (reminder_mails_by_pair) and those of the booker, who causes them
    (reminder_mails_by_booker, session_mails_by_sender). Only while KEEP_FOR_OTHERS session mails
    are left for mails that are not tried again. See rate_limit.py. Not given back if a mail is
    then skipped (_WhileActive): that needs a cancellation within those seconds."""
    pair = "-".join(str(s) for s in sorted((booker_id, owner_id)))
    # A soft limit: left() and try_hit_all are two steps, so other mails may count in between;
    # with one tick at a time the 30 hold closely enough (review of #31 by CS 1).
    if rate_limit.session_mails_total.left("all") < 2 + KEEP_FOR_OTHERS:
        return False
    return rate_limit.try_hit_all(
        (rate_limit.mails_total, "all", 2),
        (rate_limit.session_mails_total, "all", 2),
        # the booker caused the session, so the reminders count on their 30 as well (review
        # after #14): otherwise fewer accounts would use up the session mails of everyone
        (rate_limit.session_mails_by_sender, str(booker_id), 2),
        (rate_limit.reminder_mails_total, "all", 2),
        (rate_limit.reminder_mails_by_pair, pair, 2),
        (rate_limit.reminder_mails_by_booker, str(booker_id), 2),
    )


class _WhileActive:
    """Sends a reminder only while its session is still active: the booking is read again right
    before each mail (security review of package H, second round). Nor once it moved (#54): the
    move takes ``reminded_at`` back, and the reminder comes again for the new start, so the
    second mail would name the old one (review of #61 by CS 2)."""

    def __init__(self, db: Session, mailer: EmailSender, booking_id: int) -> None:
        self.db, self.mailer, self.booking_id = db, mailer, booking_id

    def send(self, mail: Mail) -> None:
        status, reminded = self.db.execute(
            select(Booking.status, Booking.reminded_at).where(Booking.id == self.booking_id)
        ).one()
        if status is not BookingStatus.ACTIVE:
            log.info("Booking %s cancelled meanwhile; reminder not sent", self.booking_id)
            return
        if reminded is None:
            log.info("Booking %s moved meanwhile; reminder not sent", self.booking_id)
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
    return session_reminder_mail(to, partner, start, plan, calendar.session_link(booking_id))


def suspension_cancellations(
    db: Session, now: datetime, mailer: EmailSender, until: dict[int, datetime] | None = None
) -> dict[str, int]:
    """FR-29: the future sessions of a suspended student are cancelled, without points for anyone
    (CancelReason.SUSPENSION). Both are told: the other student per session, only that it does not
    take place; the suspended student once, with all sessions of this tick and the end of the
    suspension (#32: one mail per session were 300 mails for 150 bookings). A slot of the suspended
    student is withdrawn; a slot they booked is free again for others.

    Runs in every tick, so a suspension from a late cancellation (FR-10) reaches the bookings
    within 10 minutes. Each booking is locked while it is decided, like in setup_deadlines; its
    mails are PendingNotices, written with the cancellation and sent at the end (_send_notices).
    ``until``: rules.suspensions, computed once by the tick for this job and suspension_lifted
    (review of PR #28 by CS 1).
    """
    counts = {"suspension_cancellations": 0}
    if until is None:
        until = rules.suspensions(db, now)
    due = (
        select(Booking.id)
        .join(Slot, Slot.id == Booking.slot_id)
        .where(
            Booking.status == BookingStatus.ACTIVE,
            Slot.start > now,
            or_(Booking.booker_id.in_(until), Slot.owner_id.in_(until)),
        )
        .order_by(Slot.start)
    )
    ids = db.scalars(due).all() if until else []  # none suspended: only the notices below
    for booking_id in ids:
        # The booking alone, then its slot in a query of its own (_slot_of): with the slot in the
        # join, a session moved to a new slot row (#54) while this waited for the lock was not
        # found and only cancelled in the next tick (approval of #61 by CS 2).
        booking = db.scalar(
            select(Booking)
            .where(Booking.id == booking_id, Booking.status == BookingStatus.ACTIVE)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if booking is None:  # cancelled in the meantime
            db.rollback()
            continue
        slot = _slot_of(db, booking)
        booking.status = BookingStatus.CANCELLED
        booking.cancelled_at = now
        booking.cancel_reason = CancelReason.SUSPENSION  # FR-29: no points for anyone
        session_files.drop(db, booking.id)  # #55
        booking.calendar_sequence += 1  # FR-37: the cancellation removes the entry
        if slot.owner_id in until:
            slot.deleted_at = now  # withdrawn, like when the owner cancels (FR-10)
        for student_id in (booking.booker_id, slot.owner_id):
            suspended = student_id in until
            kind = NoticeKind.SUSPENDED if suspended else NoticeKind.PARTNER_SUSPENDED
            db.add(_notice(booking, student_id, kind))
        db.commit()
        session_mail.give_back_deadline(booking, slot.start)  # FR-12 will not cancel it now
        counts["suspension_cancellations"] += 1
    _send_notices(db, now, mailer, [NoticeKind.PARTNER_SUSPENDED, NoticeKind.SUSPENDED], until)
    return counts


def _notice(booking: Booking, student_id: int, kind: NoticeKind) -> PendingNotice:
    return PendingNotice(booking_id=booking.id, student_id=student_id, kind=kind)


def _name(db: Session, student_id: int) -> str:
    profile = db.get(Profile, student_id)
    return profile.name if profile else "your partner"


# A mail of the tick about a session that starts within this time must reach the student
# (_send_notices): like a cancellation within 48 hours (api/bookings.py, CANCEL_MAIL_ALWAYS).
PRIORITY_BEFORE = timedelta(hours=48)


def _send_notices(
    db: Session,
    now: datetime,
    mailer: EmailSender,
    kinds: list[NoticeKind],
    until: dict[int, datetime] | None = None,
) -> None:
    """The mails of the tick's cancellations (PendingNotice of ``kinds``), the earliest session
    first. Review of PR #35 by CS 2: before, a mail that did not fit the budget was lost, with
    the booking already cancelled; now its notice stays and a later tick sends it, as long as the
    session has not started (then it is dropped: the overview shows the cancellation).

    Each notice is locked, its mail counted and the notice deleted in one commit, then the mail is
    sent: a tick at the same moment skips it (skip_locked), so it goes once. A failure of the mail
    service is logged and not tried again, like the other mails of the tick. A mail that cannot be
    built is logged and its notice stays (second review of PR #35 by CS 2): before, the error
    stopped the tick, every 10 minutes.

    Budgets: FR-12 was paid ahead with its reminder (setup_deadlines, second round), so only the
    removal of its entry is counted, on the limits of the booker. A session of FR-29 within
    PRIORITY_BEFORE on mails_total, whose last 15 no student can fill (rate_limit.py); a later
    one on session_mails_total as well. The suspended student gets one mail with all their
    sessions (SUSPENDED), with the end of the suspension from ``until``; no longer suspended,
    their notices are dropped."""
    pending = db.execute(
        select(PendingNotice.booking_id, PendingNotice.student_id, PendingNotice.kind, Slot.start)
        .join(Booking, Booking.id == PendingNotice.booking_id)
        .join(Slot, Slot.id == Booking.slot_id)
        .where(PendingNotice.kind.in_(kinds))
        .order_by(
            Slot.start,
            PendingNotice.booking_id,
            PendingNotice.student_id != Booking.booker_id,  # the booker first
        )
    ).all()
    db.rollback()
    summaries: dict[int, list[int]] = {}
    for booking_id, student_id, kind, start in pending:
        if kind is NoticeKind.SUSPENDED:
            summaries.setdefault(student_id, []).append(booking_id)
            continue
        notice = db.scalar(
            select(PendingNotice)
            .where(PendingNotice.booking_id == booking_id, PendingNotice.student_id == student_id)
            .with_for_update(skip_locked=True)
        )
        if notice is None:  # sent by another tick, or being sent
            db.rollback()
            continue
        if start <= now:
            _drop(db, [notice])
            continue
        try:
            built = _notice_mail(db, notice, now)
        except Exception:
            db.rollback()
            log.exception("The mail of the notice for booking %s could not be built", booking_id)
            continue
        mail = _system_mail(*built)
        if mail is None:  # over the budget: the notice stays for a later tick
            db.rollback()
            continue
        db.delete(notice)
        db.commit()
        _send_logged(mailer, mail, booking_id)
    for student_id, booking_ids in summaries.items():
        _send_summary(db, now, mailer, student_id, booking_ids, (until or {}).get(student_id))


def _notice_mail(db: Session, notice: PendingNotice, now: datetime) -> tuple:
    """The mail of one notice to the other student, with its budgets, for _system_mail."""
    booking = db.get(Booking, notice.booking_id)
    slot = db.get(Slot, booking.slot_id)
    student_id = notice.student_id
    partner_id = slot.owner_id if student_id == booking.booker_id else booking.booker_id
    email = db.scalar(select(User.email).where(User.id == student_id))
    removal = None
    if calendar.has_entry(booking, student_id):  # FR-37: the mail removes the entry
        removal = calendar.cancellation(calendar.entry(db, booking, slot, student_id), email)
    if notice.kind is NoticeKind.SETUP_CANCELLED:  # FR-12: always within 48 h of the start
        mail = setup_cancelled_mail(email, _name(db, partner_id), slot.start, calendar=removal)
        # paid ahead with the reminder; the removal on the limits of the booker, who caused it
        return mail, booking.id, [], booking.booker_id
    checks: list = [(rate_limit.mails_total, "all")]
    mail = partner_suspended_mail(  # FR-29: the partner is the suspended student
        email,
        _name(db, partner_id),
        slot.start,
        slot_open=student_id == slot.owner_id,
        teams=has_teams_meeting(db.get(BookingSetup, booking.id)),
        calendar=removal,
    )
    if slot.start - now > PRIORITY_BEFORE:  # #32: a later session counts as a session mail
        checks.append((rate_limit.session_mails_total, "all"))
    return mail, booking.id, checks, partner_id


def _send_summary(
    db: Session,
    now: datetime,
    mailer: EmailSender,
    student_id: int,
    booking_ids: list[int],
    ends: datetime | None,
) -> None:
    """FR-29: the one mail to the suspended student, with every session of their notices. A
    mail that cannot be built is logged and the notices stay, like in _send_notices."""
    try:
        _send_summary_of(db, now, mailer, student_id, booking_ids, ends)
    except Exception:
        db.rollback()
        log.exception("The summary of the suspension of student %s could not be sent", student_id)


def _send_summary_of(
    db: Session,
    now: datetime,
    mailer: EmailSender,
    student_id: int,
    booking_ids: list[int],
    ends: datetime | None,
) -> None:
    notices = db.scalars(
        select(PendingNotice)
        .where(
            PendingNotice.student_id == student_id,
            PendingNotice.kind == NoticeKind.SUSPENDED,
            PendingNotice.booking_id.in_(booking_ids),
        )
        .with_for_update(skip_locked=True)
    ).all()
    email = db.scalar(select(User.email).where(User.id == student_id))
    sessions, removals = [], []
    for notice in notices:
        booking = db.get(Booking, notice.booking_id)
        slot = db.get(Slot, booking.slot_id)
        if slot.start <= now:
            continue
        partner_id = slot.owner_id if student_id == booking.booker_id else booking.booker_id
        removal = None
        if calendar.has_entry(booking, student_id):
            removal = calendar.cancellation(calendar.entry(db, booking, slot, student_id), email)
        sessions.append(CancelledSession(_name(db, partner_id), slot.start, removal is not None))
        removals.append(removal)
    if ends is None or not sessions:  # started, or no longer suspended (FR-27 tells them)
        _drop(db, notices)
        return
    # One session: its entry leaves the calendar with the mail, as before (FR-37)
    removal = removals[0] if len(sessions) == 1 else None
    mail = suspended_cancelled_mail(email, sessions, ends, calendar=removal)
    mail = _system_mail(mail, None, [(rate_limit.mails_total, "all")], student_id)
    if mail is None:  # over the budget: the notices stay for a later tick
        db.rollback()
        return
    for notice in notices:  # also those of sessions that started: they are not in the mail
        db.delete(notice)
    db.commit()
    _send_logged(mailer, mail, None)


def _drop(db: Session, notices: list[PendingNotice]) -> None:
    """Notices whose mail would come too late: the session started or the suspension ended."""
    for notice in notices:
        log.info("No mail for booking %s any more; notice dropped", notice.booking_id)
        db.delete(notice)
    db.commit()


def _system_mail(
    mail: Mail, booking_id: int | None, checks: list, removed_by: int | None = None
) -> Mail | None:
    """A mail of the tick, checked and counted in one step on ``checks`` (#32: before it always
    went and only counted, so a suspension with 150 bookings used up the day). Its calendar part,
    which removes the entry, only while removal_mails_total has room and the removals of the
    student who caused it (``removed_by``: the suspended student of FR-29, review of PR #35 by
    CS 2, otherwise one suspension used up the 40 of everyone; the booker of FR-12, second round);
    otherwise the mail goes without it and says so. None: over the limit, not sent; the caller
    keeps its notice for a later tick. With no ``checks`` (FR-12, paid ahead) it always goes."""
    if mail.calendar is not None and mail.calendar.method == "CANCEL":
        removal: list = [(rate_limit.removal_mails_total, "all")]
        if removed_by is not None:
            removal.append((rate_limit.removal_mails_by_sender, str(removed_by)))
        if rate_limit.try_hit_all(*checks, *removal):
            return mail
        if rate_limit.try_hit_all(*checks):
            log.warning("Removal limit reached; booking %s is cancelled without it", booking_id)
            return without_entry(mail)
    elif rate_limit.try_hit_all(*checks):
        return mail
    log.warning(
        "Mail limit reached; %r (booking %s) waits for a later tick", mail.subject, booking_id
    )
    return None


def _send_logged(mailer: EmailSender, mail: Mail, booking_id: int | None) -> None:
    """A mail of the tick: a failure is logged and does not stop the other jobs."""
    try:
        mailer.send(mail)
    except Exception:
        log.exception("Sending %r for booking %s failed", mail.subject, booking_id)


def _remind(
    db: Session,
    mailer: EmailSender,
    booking: Booking,
    slot: Slot,
    template: Callable[..., Mail],
    owner_only: bool = False,
) -> None:
    """The reminders of FR-9 and FR-12: one mail to each student, from ``template(to, partner,
    start)``; ``owner_only``: to the student with the slot alone (FR-12 over the booker's limit).
    The mails were counted by the caller before the booking was marked (_reserve,
    setup_deadlines); the tick's other mails go through _send_notices. A failed mail is logged
    and does not stop the other jobs: the overview shows the session."""
    pair = [(slot.owner_id, booking.booker_id)]
    if not owner_only:
        pair.insert(0, (booking.booker_id, slot.owner_id))
    for student_id, partner_id in pair:
        email = db.scalar(select(User.email).where(User.id == student_id))
        _send_logged(mailer, template(email, _name(db, partner_id), slot.start), booking.id)


SYNC_EVERY = timedelta(minutes=9)  # the tick runs every 10 minutes; FR-32 asks for 15 at most
# Seconds per tick for reading calendars. One calendar takes at most 10 s to load and 11 s to read
# (ics_parse.HARD_SECONDS), so a tick ends after about 85 s at worst, well within the 240 s of the
# Azure ingress.
SYNC_BUDGET = 60.0


def sync_calendars(db: Session, now: datetime, budget: float = SYNC_BUDGET) -> dict[str, int]:
    """FR-32: read every connected calendar again. One calendar that cannot be read does not stop
    the others; its error shows on the calendar page. FR-34 is a quiet note on "Publish slots", no
    mail (CS 1, 25.11.2026).

    At most ``budget`` seconds per tick (review of PR #14 by CS 2): slow calendars must not hold
    up the tick. What is left over is read in the next tick, the oldest first; calendars that
    failed last time come last, so a few broken links cannot take the time of all the others.
    The tick runs the deadlines of FR-12 before this (app/api/internal.py)."""
    counts = {"calendars_synced": 0, "calendars_postponed": 0}
    # One tick at a time reads calendars; a second one in the same moment leaves it to the first
    # (sixth round). One replica, so a lock of the process is enough (infra/azure-setup.sh).
    if not _SYNCING.acquire(blocking=False):
        return counts
    try:
        return _sync_due(db, now, budget, counts)
    finally:
        _SYNCING.release()


_SYNCING = threading.Lock()
# A calendar that took longer than this lately is read after the quick ones: an honest feed answers
# and is read within 2 s (#32: 5 s let calendars of 4.9 s go first every time). One never read by
# the tick (seconds None: a new link) counts as slow (review of PR #35 by CS 2: as
# quick, every new account had one read of 21 s in front).
SLOW = 2.5
# What a calendar took at worst lately (its seconds) fades by this with every read, so one slow
# answer counts for about 10 reads and a calendar must be quick that often to be in front again
# (#32: in memory, the last read only, alternating kept a slow calendar in front; review of PR #35:
# halved, 4 quick reads and a slow one were in front every 5th time).
SLOW_FADES = 0.8
# Seconds of a tick's SYNC_BUDGET for the slow calendars together (review of PR #35 by CS 2): a few
# slow ones cannot take the time of all the others; the rest of them is read in a later tick.
SLOW_BUDGET = 20.0


def _slow(source: CalendarSource | Row) -> bool:
    return source.seconds is None or source.seconds > SLOW


def _sync_due(db: Session, now: datetime, budget: float, counts: dict[str, int]) -> dict[str, int]:
    """Each connected calendar on its own, also several of one student (#50). The values are
    read once at the start, not as objects of ``db``: a calendar removed during the tick would be
    loaded again after the next commit and fail."""
    due = db.execute(
        select(
            CalendarSource.id,
            CalendarSource.student_id,
            CalendarSource.url,
            CalendarSource.connected_at,
            CalendarSource.error,
            CalendarSource.seconds,
        )
        .where(
            or_(
                CalendarSource.synced_at.is_(None),
                CalendarSource.synced_at <= now - SYNC_EVERY,
            ),
        )
        .order_by(
            CalendarSource.error.is_not(None),
            CalendarSource.synced_at.asc().nulls_first(),
            CalendarSource.id,
        )
    ).all()
    # Calendars that failed come last (above), and so do those that took long lately, if they
    # worked: a few slow ones must not hold up all the others (eighth round, #32).
    due.sort(key=lambda s: (s.error is not None, _slow(s)))
    # Then the first calendar of every student before anyone's second (review of #60 by CS 2):
    # with three calendars an account took three times its share, and about 8 accounts whose
    # calendars answer just under SLOW filled the budget, 25 before #50. What is postponed has
    # the oldest read and comes first among its kind in the next tick.
    seen: Counter[int] = Counter()
    nth = {}
    for source in due:
        nth[source.id] = seen[source.student_id]
        seen[source.student_id] += 1
    due.sort(key=lambda s: (s.error is not None, _slow(s), nth[s.id]))
    stop_at = time.monotonic() + budget
    slow_until = None  # the slow ones share SLOW_BUDGET, from the first of them on
    postponed = 0
    for index, source in enumerate(due):
        if time.monotonic() > stop_at:
            postponed += len(due) - index
            break
        if _slow(source):
            slow_until = slow_until or time.monotonic() + SLOW_BUDGET
            if time.monotonic() > slow_until:
                postponed += 1  # the quick ones that failed last time still get their turn
                continue
        source_id, student_id, before = source.id, source.student_id, source.seconds
        link = (source_id, source.connected_at)
        began = time.monotonic()
        try:
            stored = busy.sync(db, source, now)
        except busy.Busy:  # the tick's own fetch or process is not available (a process that
            # could not start): the rest comes later
            db.rollback()
            postponed += len(due) - index
            break
        except Exception:  # one broken calendar must not stop the others (review)
            db.rollback()
            log.exception("Reading calendar %s of student %s failed", source_id, student_id)
            _note_seconds(db, link, time.monotonic() - began, before)
            continue
        if stored:  # removed meanwhile: not read (review of #60 by CS 2)
            counts["calendars_synced"] += 1
        _note_seconds(db, link, time.monotonic() - began, before)  # no row then: does nothing
    counts["calendars_postponed"] = postponed
    return counts


def _note_seconds(
    db: Session, link: tuple[int, datetime], seconds: float, before: float | None
) -> None:
    """The worst time lately (seconds of the calendar): this read, or the one before, faded. Only
    while the calendar is still the one read (third review of PR #35 by CS 2): a link connected
    during the read starts without a time. ``link``: its id and when it was connected, as
    busy.sync compares them, so the same link connected again starts without a time too (review
    of PR #41 by CS 2). A failure is logged and the next calendar is read (fourth review: in the
    except of _sync_due, it stopped the other calendars of the tick)."""
    worst = max(seconds, (before or 0.0) * SLOW_FADES)
    try:
        db.execute(
            update(CalendarSource)
            .where(CalendarSource.id == link[0], CalendarSource.connected_at == link[1])
            .values(seconds=round(worst, 2))
        )
        db.commit()
    except Exception:
        db.rollback()
        log.exception("Noting the time of calendar %s failed", link[0])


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
    (review of PR #28 by CS 1): a failed try comes back after LIFTED_MAIL_RETRY_AFTER, at most
    MAX_LIFTED_MAIL_TRIES times. The notice stays locked while the mail is sent; a second tick at
    the same moment skips it (skip_locked), so it is sent once. ``until``: as in
    suspension_cancellations."""
    counts = {"suspension_lifted_mails": 0}
    if until is None:
        until = rules.suspensions(db, now)
    # #52: a deleted account has no address; its suspension still counts (it comes back with
    # the address), but nobody is told when it ends
    deleted = set(
        db.scalars(select(User.id).where(User.id.in_(until), User.deleted_at.is_not(None)))
    )
    until = {student: end for student, end in until.items() if student not in deleted}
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
            notice.lifted_mail_tries, notice.lifted_mail_tried_at = 0, None
    try:
        db.commit()
    except IntegrityError:  # another tick noted the same student a moment ago: the next tick
        db.rollback()  # sees both and goes on (code review of package G)
        return counts

    retry_before = now - LIFTED_MAIL_RETRY_AFTER
    for student_id, notice in notices.items():
        if student_id in until or notice.lifted_mail_at is not None:
            continue
        locked = db.scalar(
            select(SuspensionNotice)
            .where(
                SuspensionNotice.student_id == student_id,
                SuspensionNotice.lifted_mail_at.is_(None),
                SuspensionNotice.lifted_mail_tries < MAX_LIFTED_MAIL_TRIES,
                or_(
                    SuspensionNotice.lifted_mail_tried_at.is_(None),
                    SuspensionNotice.lifted_mail_tried_at <= retry_before,
                ),
            )
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        )
        if locked is None:  # sent, being sent by another tick, given up, or not due again yet
            db.rollback()
            continue
        # On mails_total like every mail but sign-up and reset, as one that must go out (#32);
        # over it the notice stays, without counting as a failed try, for the next tick.
        if not rate_limit.mails_total.try_hit("all"):
            db.rollback()
            log.warning("Mail limit reached; end of suspension of student %s postponed", student_id)
            continue
        email = db.scalar(select(User.email).where(User.id == student_id))
        link = f"{get_settings().app_base_url.rstrip('/')}/blacklist"
        try:
            mailer.send(suspension_lifted_mail(email, link))
        except Exception:
            # not sent, so not counted: each of the 3 tries took one more (third review of #35)
            rate_limit.mails_total.undo("all")
            locked.lifted_mail_tries += 1
            locked.lifted_mail_tried_at = now
            tries = locked.lifted_mail_tries
            db.commit()  # releases the lock; a later tick tries again
            log.exception(
                "Sending the end of the suspension to student %s failed (try %s of %s)",
                student_id,
                tries,
                MAX_LIFTED_MAIL_TRIES,
            )
            if tries >= MAX_LIFTED_MAIL_TRIES:
                log.error("Gave up the end-of-suspension mail to student %s", student_id)
            continue
        locked.lifted_mail_at = now
        db.commit()
        counts["suspension_lifted_mails"] += 1
    return counts


def calendar_failing_mails(db: Session, now: datetime, mailer: EmailSender) -> dict[str, int]:
    """Package H (idea of CS 2 for #24): a student whose connected calendar has not been read for
    busy.FAILING_AFTER gets one mail, the same moment the overview shows its note. Once per
    failure and calendar (#50): the next only after a successful read (``synced_at`` later than
    the mail). One mail for all the calendars of a student that fail (review of #60 by CS 2:
    when a provider fails, three calendars sent three mails and used the 20 a day three times as
    fast; about 7 accounts could put off the mails of all others to the next day). The mail names
    all of them that cannot be read at that moment (re-review of #60 by CS 2).

    At most once: the student's calendars are locked and marked before the mail goes out, like
    FR-9; the mark is each failure's last good read (``synced_at``). The mail counts on
    mails_total, session_mails_total and its own calendar_mails_total (20), and leaves
    KEEP_FOR_OTHERS session mails to the mails that are not tried again; if it does not fit, the
    next tick tries again."""
    counts = {"calendar_failing_mails": 0}
    due = (
        select(CalendarSource.student_id)
        .where(
            CalendarSource.error.is_not(None),
            CalendarSource.synced_at <= now - busy.FAILING_AFTER,
            or_(
                CalendarSource.failing_mailed_at.is_(None),
                CalendarSource.failing_mailed_at != CalendarSource.synced_at,
            ),
        )
        .group_by(CalendarSource.student_id)
        .order_by(  # the oldest failures first, when the 20 a day run out (review of #33)
            func.min(CalendarSource.synced_at), CalendarSource.student_id
        )
    )
    postponed = 0
    for student_id in db.scalars(due).all():
        locked = db.scalars(
            select(CalendarSource)
            .where(CalendarSource.student_id == student_id)
            .order_by(CalendarSource.id)  # as the calendar page lists them
            .with_for_update()
            .execution_options(populate_existing=True)
        ).all()
        new = [
            source
            for source in locked
            if busy.failing(source, now) and source.failing_mailed_at != source.synced_at
        ]
        if not new:
            db.rollback()  # read again, removed or told in the meantime
            continue
        # Re-review of #60 by CS 2: A failing since midnight and B since six gave two mails, and
        # the second did not name A. The mail names every calendar that cannot be read now, also
        # one under FAILING_AFTER or one told before, and marks them all: B gets no mail of its
        # own later, and a later mail names A again while it still fails.
        failing = [s for s in locked if s.error is not None and s.synced_at is not None]
        if rate_limit.session_mails_total.left("all") < 1 + KEEP_FOR_OTHERS or not (
            rate_limit.try_hit_all(
                (rate_limit.mails_total, "all"),
                (rate_limit.session_mails_total, "all"),
                (rate_limit.calendar_mails_total, "all"),
            )
        ):
            db.rollback()  # not marked: the next tick tries again
            postponed += 1
            continue
        told = [FailingCalendar(busy.label(s.name, s.url), s.synced_at, s.error) for s in failing]
        for source in failing:
            # the failure itself is marked (its last good read), not this tick's time: a read
            # that another tick stores meanwhile cannot hide the next failure (code review of
            # package H)
            source.failing_mailed_at = source.synced_at
        db.commit()
        email = db.scalar(select(User.email).where(User.id == student_id))
        link = f"{calendar.base_url()}/calendar"
        try:
            mailer.send(calendar_failing_mail(email, told, link))
        except Exception:  # not sent again, like the other mails of the tick
            log.exception("Sending the calendar mail to student %s failed", student_id)
            continue
        counts["calendar_failing_mails"] += 1
    if postponed:
        log.warning("Mail limit reached; %s calendar mails postponed", postponed)
    return counts

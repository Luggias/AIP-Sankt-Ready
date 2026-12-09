"""Mails about one session (booking, setup change, cancellation), within their own limits (CS 1).

Booking, changing the setup and cancelling early cost nothing, so doing it again and again could
flood an inbox and use up the daily mail budget (review of FR-10). These mails therefore have
limits of their own (app/services/rate_limit.py): per recipient and sender, per recipient, per
student who caused them, and a daily cap below the daily total, so the sign-up and reset mails
always keep room (review of PR #14 by CS 2).

A mail that removes a calendar entry the recipient has (``removal``) is never held back by the
limits of one student or pair: otherwise a session booked and cancelled again and again stayed in
the calendar for good, since the invitation had passed and the cancellation did not (fourth
round). The mail that brought the entry (``entry``) counts twice on the student's limit instead
(fifth round). Removals have a daily cap of their own (removal_mails_total): entries gathered over
many days and removed at once must not use up the mails for sign-up and reset (sixth round); and
one per student who causes them (removal_mails_by_sender), so a few accounts cannot use up the
cap for everyone (seventh round).

Over the caps for removals, a cancellation to the partner still goes out, without the part that
removes the entry: only the removal is lost, not the message (eighth round). It then says to delete
the entry by hand, and counts like any other session mail (fourth review of PR #35 by CS 2): #32
had it count like one shortly before the start, so a few accounts that filled the caps for
removals moved their cancellations weeks ahead onto the 15 urgent ones without a point, and on a
full day a cancellation 30 hours ahead did not reach the partner. With the session limits full as
well it is skipped: it comes more than 48 hours ahead, and the pages show it. A removal alone (the
student's own, or after turning invitations off) has nothing else to say and is skipped.

A cancellation less than 48 hours before the start (``urgent``) must reach the partner (review
of PR #13, CS 1), also when it removes an entry: it passes the caps above, which others can fill
(seventh round), and counts on urgent_mails_total (25) instead, so these mails cannot use up the
mails of the tick (review of PR #35 by CS 2), and on the canceller's own urgent_mails_by_sender
(5), since between 24 and 48 hours it costs no point and could be repeated (sixth round), and
on free_urgent_mails_total (15 of the 25, third review of PR #35 by CS 2). One that costs a point
(``always``) only counts on the 25, of which the free ones leave it 10: it cannot be repeated for
free, and before, accounts that cancelled 24 to 48 hours ahead, for free, filled the 25, so it
did not reach the partner.

Every other mail counts on session_mails_total (120) and, as one a student causes, on
student_session_mails_total (90 of them), so the reminders and deadlines of FR-12 keep 30 (fourth
review of PR #35 by CS 2).

Beyond a limit a mail is skipped and the action stands; a failed mail is only logged, since the
booking or change is already saved and the pages show it.
"""

import logging
from datetime import datetime
from typing import Literal

from app.models import Booking
from app.services import rate_limit, rules
from app.services.email import EmailSender, Mail, without_entry

log = logging.getLogger(__name__)

LIMITS = {
    "cancel": (
        rate_limit.cancel_mails_by_pair,
        rate_limit.cancel_mails_by_recipient,
        rate_limit.cancel_mails_by_sender,
    ),
    "invitation": (
        rate_limit.invitation_mails_by_pair,
        rate_limit.invitation_mails_by_recipient,
        None,
    ),
    # a declined proposal (#54): its own pair, the inbox shared with the invitations
    "decline": (
        rate_limit.decline_mails_by_pair,
        rate_limit.invitation_mails_by_recipient,
        None,
    ),
}


def send(
    mailer: EmailSender,
    mail: Mail,
    *,
    sender: int,
    kind: Literal["cancel", "invitation", "decline", "resend"],
    booking_id: int,
    own: bool = False,
    always: bool = False,
    urgent: bool = False,
    removal: bool = False,
    entry: bool = False,
) -> bool:
    """Send within the limits of ``kind``; True if the mail went out. ``own``: the mail goes to
    the student who caused it (their own calendar entry); the limit for mails to others does not
    apply. ``always``, ``urgent``, ``removal``, ``entry``: see the top. ``resend``: an entry sent
    again after turning invitations on (calendar_resends_by_student), or removed after turning
    them off.

    All limits are checked and counted in one step (try_hit_all): mails at the same moment cannot
    all pass, and a refused mail counts towards none of them."""
    checks: list = [(rate_limit.mails_total, "all")]
    if removal and not (always or urgent):
        removal_checks = [
            (rate_limit.mails_total, "all"),
            (rate_limit.removal_mails_total, "all"),
            (rate_limit.removal_mails_by_sender, str(sender)),
        ]
        if rate_limit.try_hit_all(*removal_checks):
            return _deliver(mailer, mail, booking_id)
        if own or kind != "cancel":
            log.warning("Removal limit reached; no %s mail for booking %s", kind, booking_id)
            return False
        log.warning("Removal limit reached; cancellation of booking %s goes without it", booking_id)
        mail = without_entry(mail)  # on the session limits, not the urgent ones (see the top)
    if always:  # costs a point: must reach the partner
        checks.append((rate_limit.urgent_mails_total, "all"))
    elif urgent:  # before removal: also with an entry, not on caps that others fill (see the top)
        checks.append((rate_limit.urgent_mails_total, "all"))
        checks.append((rate_limit.free_urgent_mails_total, "all"))  # 10 stay for a point
        checks.append((rate_limit.urgent_mails_by_sender, str(sender)))
    else:
        checks.append((rate_limit.session_mails_total, "all"))
        checks.append((rate_limit.student_session_mails_total, "all"))  # 30 stay for FR-12
        checks.append((rate_limit.session_mails_by_sender, str(sender), 2 if entry else 1))
        if kind == "resend":
            checks.append((rate_limit.calendar_resends_by_student, str(sender)))
        else:
            by_pair, by_recipient, to_others = LIMITS[kind]
            checks.append((by_pair, f"{mail.to.lower()} {sender}"))
            checks.append((by_recipient, mail.to))
            if to_others is not None and not own:
                checks.append((to_others, str(sender)))
    if not rate_limit.try_hit_all(*checks):
        log.warning("Mail limit reached; no %s mail for booking %s", kind, booking_id)
        return False
    return _deliver(mailer, mail, booking_id)


def _deliver(mailer: EmailSender, mail: Mail, booking_id: int) -> bool:
    try:
        mailer.send(mail)
    except Exception:
        log.exception("Sending %r for booking %s failed", mail.subject, booking_id)
        return False
    return True


def deadline_paid_ahead(start: datetime) -> list:
    """FR-12: the two cancellations of a booking whose setup is not agreed, paid ahead with its
    reminder (jobs.setup_deadlines), for the hour of the deadline, when they go (third review of
    PR #35 by CS 2: counted in the hour of the reminder, they went a day later on top of that
    day's budget)."""
    deadline = start - rules.CANCEL_BEFORE
    return [
        (rate_limit.mails_total, "all", 2, deadline),
        (rate_limit.session_mails_total, "all", 2, deadline),
    ]


def give_back_deadline(booking: Booking, start: datetime) -> None:
    """The cancellations of FR-12 paid ahead for a booking that is cancelled otherwise, by a
    student (FR-10) or a suspension (FR-29), before the tick did: they will not go (third review
    of PR #35 by CS 2). Call it once, with the cancellation.

    Not for an agreed booking: a new setup before the start takes the agreement back, and the
    deadline cancels it after all. Its 2 + 2 stay counted until a day after the deadline, which is
    the start (rate_limit._count), so from the reminder, 36 to 48 hours ahead, until the start
    (fourth review of PR #35 by CS 2): on a day with N bookings that were reminded and then agreed,
    2 * N of mails_total (200) and of session_mails_total (120) are held for mails that do not
    go, 20 of each for 10 such bookings. Given back at the agreement, they would have to be paid
    again when it is taken back, and over the budget the deadline could then not cancel."""
    if booking.setup_reminded_at is not None:
        give_back_deadline_at(start)


def give_back_deadline_at(start: datetime) -> None:
    """The same for a session that moved (#54): its reminder was sent, its deadline mails paid
    for the old ``start``; the tick reminds again for the new one and pays again."""
    for limiter, key, weight, at in deadline_paid_ahead(start):
        limiter.undo(key, weight, at)

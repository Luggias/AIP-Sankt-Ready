"""Mails about one session (booking, setup change, cancellation), within their own limits (CS 1).

Booking, changing the setup and cancelling early cost nothing, so doing it again and again could
flood an inbox and use up the daily mail budget (review of FR-10). These mails therefore have
their own limits per recipient and per student who caused them, and count towards the daily total.
They never touch the limits of the sign-up and reset mails, so nobody can block another student's
reset mails this way. Beyond a limit a mail is skipped and the action stands; a failed mail is only
logged, since the booking or change is already saved and the pages show it.
"""

import logging
from typing import Literal

from app.services import rate_limit
from app.services.email import EmailSender, Mail

log = logging.getLogger(__name__)

LIMITS = {
    "cancel": (rate_limit.cancel_mails_by_recipient, rate_limit.cancel_mails_by_sender),
    "invitation": (
        rate_limit.invitation_mails_by_recipient,
        rate_limit.invitation_mails_by_sender,
    ),
}


def send(
    mailer: EmailSender,
    mail: Mail,
    *,
    sender: int,
    kind: Literal["cancel", "invitation"],
    booking_id: int,
    own: bool = False,
) -> bool:
    """Send within the limits of ``kind``; True if the mail went out. ``own``: the mail goes to
    the student who caused it (their own calendar entry); it counts only for their inbox, not as
    sent to others."""
    by_recipient, by_sender = LIMITS[kind]
    if (
        by_recipient.blocked(mail.to)
        or (not own and by_sender.blocked(str(sender)))
        or rate_limit.mails_total.blocked("all")
    ):
        log.warning("Mail limit reached; no %s mail for booking %s", kind, booking_id)
        return False
    try:
        mailer.send(mail)
    except Exception:
        log.exception("Sending %r for booking %s failed", mail.subject, booking_id)
        return False
    by_recipient.hit(mail.to)
    if not own:
        by_sender.hit(str(sender))
    rate_limit.mails_total.hit("all")
    return True

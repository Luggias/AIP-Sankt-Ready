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
    always: bool = False,
) -> bool:
    """Send within the limits of ``kind``; True if the mail went out. ``own``: the mail goes to
    the student who caused it (their own calendar entry); it counts only for their inbox, not as
    sent to others. ``always``: a real cancellation shortly before the session, which must reach
    the partner (review of PR #13, decided by CS 1); only the daily total applies.

    All limits are checked and counted in one step (try_hit_all): mails at the same moment cannot
    all pass, and a refused mail counts towards none of them."""
    by_recipient, by_sender = LIMITS[kind]
    checks = [(rate_limit.mails_total, "all")]
    if not always:
        checks.append((by_recipient, mail.to))
        if not own:
            checks.append((by_sender, str(sender)))
    if not rate_limit.try_hit_all(*checks):
        log.warning("Mail limit reached; no %s mail for booking %s", kind, booking_id)
        return False
    try:
        mailer.send(mail)
    except Exception:
        log.exception("Sending %r for booking %s failed", mail.subject, booking_id)
        return False
    return True

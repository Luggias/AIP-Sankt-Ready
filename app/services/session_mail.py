"""Mails about one session (booking, setup change, cancellation), within their own limits (CS 1).

Booking, changing the setup and cancelling early cost nothing, so doing it again and again could
flood an inbox and use up the daily mail budget (review of FR-10). These mails therefore have
their own limits per recipient and sender, per recipient and per student who caused them, and a
daily cap of their own below the daily total (session_mails_total), so the sign-up and reset mails
always keep room (review of PR #14 by CS 2). Beyond a limit a mail is skipped and the action
stands; a failed mail is only logged, since the booking or change is already saved and the pages
show it.
"""

import logging
from typing import Literal

from app.services import rate_limit
from app.services.email import EmailSender, Mail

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
    the partner (review of PR #13, decided by CS 1); only the daily total applies (it costs a point,
    so it cannot be repeated for free).

    All limits are checked and counted in one step (try_hit_all): mails at the same moment cannot
    all pass, and a refused mail counts towards none of them."""
    by_pair, by_recipient, by_sender = LIMITS[kind]
    checks = [(rate_limit.mails_total, "all")]
    if not always:
        checks.append((rate_limit.session_mails_total, "all"))
        checks.append((by_pair, f"{mail.to.lower()} {sender}"))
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

"""Mails about one session (booking, setup change, cancellation), within their own limits (CS 1).

Booking, changing the setup and cancelling early cost nothing, so doing it again and again could
flood an inbox and use up the daily mail budget (review of FR-10). These mails therefore have
limits of their own (app/services/rate_limit.py): per recipient and sender, per recipient, per
student who caused them, and a daily cap below the daily total, so the sign-up and reset mails
always keep room (review of PR #14 by CS 2).

A mail that removes a calendar entry the recipient has (``removal``) is never held back by the
limits of one student or pair, nor by session_mails_total: otherwise a session booked and
cancelled again and again stayed in the calendar for good, since the invitation had passed and
the cancellation did not (fourth round). It is paid ahead instead: the mail that brought the entry
(``entry``) counts twice, on session_mails_by_sender and session_mails_total, so every mail a
student causes counts on their limit, and removals cannot use up the cap (fifth round). Only
mails_total applies to a removal. Beyond a limit a mail is skipped and the action stands; a failed
mail is only logged, since the booking or change is already saved and the pages show it.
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
        None,
    ),
}


def send(
    mailer: EmailSender,
    mail: Mail,
    *,
    sender: int,
    kind: Literal["cancel", "invitation", "resend"],
    booking_id: int,
    own: bool = False,
    always: bool = False,
    removal: bool = False,
    entry: bool = False,
) -> bool:
    """Send within the limits of ``kind``; True if the mail went out. ``own``: the mail goes to
    the student who caused it (their own calendar entry); the limit for mails to others does not
    apply. ``always``: a real cancellation shortly before the session, which must reach the
    partner (review of PR #13, decided by CS 1); only the daily total applies. ``removal``: the
    mail removes an entry the recipient has (see the top). ``entry``: the mail brings an entry,
    whose removal it pays ahead. ``resend``: an entry sent again after turning invitations on
    (calendar_resends_by_student), or removed after turning them off.

    All limits are checked and counted in one step (try_hit_all): mails at the same moment cannot
    all pass, and a refused mail counts towards none of them."""
    checks: list = [(rate_limit.mails_total, "all")]
    if always or removal:  # must reach the recipient; a removal is paid ahead (see the top)
        pass
    else:
        weight = 2 if entry else 1
        checks.append((rate_limit.session_mails_total, "all", weight))
        checks.append((rate_limit.session_mails_by_sender, str(sender), weight))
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
    try:
        mailer.send(mail)
    except Exception:
        log.exception("Sending %r for booking %s failed", mail.subject, booking_id)
        return False
    return True

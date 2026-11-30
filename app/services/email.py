"""Sending e-mails behind one interface (CS 1); templates and wording are refined by CS 2.

Backends (``MAIL_BACKEND``):
- ``console``: print the mail to the log (default, nothing leaves the machine)
- ``smtp``: SMTP, locally to Mailpit (http://localhost:8025); with ``SMTP_USER``/``SMTP_PASSWORD``
  and STARTTLS also Brevo's SMTP relay (smtp-relay.brevo.com:587)
- ``brevo``: Brevo HTTP API in production (key only as a secret, NFR-5)

Calendar invitations (FR-36, FR-37): a mail can carry an iCalendar part. Over SMTP it goes out the
way Outlook and Exchange recognise as a meeting request (``multipart/alternative`` with
``text/calendar; method=REQUEST|CANCEL``), so they put it into the calendar themselves. The Brevo
HTTP API cannot shape the MIME parts; there it goes as an ``invite.ics`` attachment, which Gmail
and Apple Mail read as an invitation, while Outlook only shows the file.

Test mail with the configured backend (e.g. Brevo, with the key in your local .env):

    uv run python -m app.services.email firstname.lastname@student.unisg.ch
"""

import base64
import logging
import smtplib
import ssl
from dataclasses import dataclass
from datetime import datetime
from email.message import EmailMessage
from email.utils import formataddr
from functools import lru_cache
from typing import Protocol

import httpx

from app.config import Settings, get_settings
from domain.zones import ZURICH

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class CalendarPart:
    """An iCalendar invitation (iMIP, RFC 6047); ``method`` is the METHOD inside ``ics``."""

    method: str  # REQUEST or CANCEL
    ics: str


@dataclass(frozen=True)
class Mail:
    to: str
    subject: str
    text: str
    calendar: CalendarPart | None = None


class EmailSender(Protocol):
    def send(self, mail: Mail) -> None: ...


class ConsoleSender:
    def send(self, mail: Mail) -> None:
        invitation = f" (calendar {mail.calendar.method})" if mail.calendar else ""
        log.warning("E-mail to %s: %s%s\n%s", mail.to, mail.subject, invitation, mail.text)


def mime_message(sender: str, mail: Mail, reply_to: str = "") -> EmailMessage:
    """The mail as MIME. An invitation becomes the second alternative ``text/calendar`` with the
    ``method`` parameter and no Content-Disposition, which is what Outlook needs to read it as a
    meeting request instead of a file (calendar spike, CS 1). Name and Reply-To as over the Brevo
    API, so switching to the SMTP relay does not send replies to noreply."""
    message = EmailMessage()
    message["From"] = formataddr(("Sankt Ready", sender))
    message["To"] = mail.to
    if reply_to:
        message["Reply-To"] = reply_to
    message["Subject"] = mail.subject
    message.set_content(mail.text)
    if mail.calendar:
        message.add_alternative(mail.calendar.ics, subtype="calendar")
        part = message.get_payload()[-1]
        part.set_param("method", mail.calendar.method)
    return message


@dataclass
class SmtpSender:
    host: str
    port: int
    sender: str
    user: str = ""
    password: str = ""
    starttls: bool = False
    reply_to: str = ""

    def send(self, mail: Mail) -> None:
        with smtplib.SMTP(self.host, self.port, timeout=10) as smtp:
            if self.starttls:
                # With a context, so the certificate and the host name are checked; without one,
                # smtplib checks neither, and the login below would go to whoever sits in between
                # (review of PR #14 by CS 2).
                smtp.starttls(context=ssl.create_default_context())
            if self.user:
                smtp.login(self.user, self.password)
            smtp.send_message(mime_message(self.sender, mail, self.reply_to))


@dataclass
class BrevoSender:
    api_key: str
    sender: str
    reply_to: str = ""

    def send(self, mail: Mail) -> None:
        body: dict = {
            "sender": {"name": "Sankt Ready", "email": self.sender},
            "to": [{"email": mail.to}],
            "subject": mail.subject,
            "textContent": mail.text,
        }
        if self.reply_to:
            body["replyTo"] = {"email": self.reply_to}
        if mail.calendar:
            content = base64.b64encode(mail.calendar.ics.encode()).decode()
            body["attachment"] = [{"name": "invite.ics", "content": content}]
        response = httpx.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={"api-key": self.api_key, "accept": "application/json"},
            json=body,
            timeout=10,
        )
        if response.is_error:
            # Brevo explains the reason (unverified sender, quota, ...); the key is not in it.
            log.error("Brevo answered %s: %s", response.status_code, response.text[:500])
        response.raise_for_status()


def make_sender(settings: Settings) -> EmailSender:
    match settings.mail_backend:
        case "smtp":
            return SmtpSender(
                settings.smtp_host,
                settings.smtp_port,
                settings.mail_from,
                settings.smtp_user,
                settings.smtp_password,
                settings.smtp_starttls,
                settings.mail_reply_to,
            )
        case "brevo":
            return BrevoSender(settings.brevo_api_key, settings.mail_from, settings.mail_reply_to)
        case _:
            return ConsoleSender()


@lru_cache
def get_email_sender() -> EmailSender:
    """FastAPI dependency; tests override it with a sender that collects the mails."""
    return make_sender(get_settings())


# --- Templates (plain text; CS 2 may replace them with nicer ones) -------------------------


def confirmation_mail(to: str, link: str) -> Mail:
    return Mail(
        to=to,
        subject="Confirm your Sankt Ready account",
        text=(
            "Hello,\n\n"
            "please confirm your e-mail address to create your Sankt Ready account.\n"
            "Open the link and enter the password you chose when you signed up:\n\n"
            f"{link}\n\n"
            "The link is valid for 24 hours.\n\n"
            "Not you? Ignore this e-mail, nothing will be created. The details are deleted\n"
            "automatically after 24 hours.\n\n"
            "Sankt Ready"
        ),
    )


def already_registered_mail(to: str, login_link: str, reset_link: str) -> Mail:
    return Mail(
        to=to,
        subject="You already have a Sankt Ready account",
        text=(
            "Hello,\n\n"
            "someone tried to create a Sankt Ready account with this address,\n"
            "but it already has one.\n\n"
            f"Log in: {login_link}\n"
            f"Forgot your password? {reset_link}\n\n"
            "If this was not you, you can ignore this e-mail.\n\n"
            "Sankt Ready"
        ),
    )


def password_reset_mail(to: str, link: str) -> Mail:
    return Mail(
        to=to,
        subject="Reset your Sankt Ready password",
        text=(
            "Hello,\n\n"
            "use this link to choose a new password:\n\n"
            f"{link}\n\n"
            "The link is valid for 1 hour and works once. If you did not ask for it,\n"
            "you can ignore this e-mail; your password stays the same.\n\n"
            "Sankt Ready"
        ),
    )


def _when(start: datetime) -> str:
    """E-mails show Zurich time (domain/types.py), e.g. "Tue 1 Dec 2026, 14:00"."""
    local = start.astimezone(ZURICH)
    return f"{local:%a} {local.day} {local:%b %Y, %H:%M}"


def setup_reminder_mail(to: str, partner: str, start: datetime, link: str) -> Mail:
    """FR-12: 48 h before the start, the setup is not agreed by both yet."""
    return Mail(
        to=to,
        subject="Agree on the setup of your mock interview",
        text=(
            "Hello,\n\n"
            f"your session with {partner} on {_when(start)} (Zurich time) has no setup\n"
            "that both of you agreed to yet. Please check it and agree, or change it:\n\n"
            f"{link}\n\n"
            "If you both have not agreed 24 hours before the start, the session is\n"
            "cancelled automatically, without points for anyone.\n\n"
            "Sankt Ready"
        ),
    )


def setup_cancelled_mail(
    to: str, partner: str, start: datetime, calendar: CalendarPart | None = None
) -> Mail:
    """FR-12: 24 h before the start, the setup was still not agreed by both."""
    return Mail(
        calendar=calendar,
        to=to,
        subject="Your mock interview was cancelled",
        text=(
            "Hello,\n\n"
            f"your session with {partner} on {_when(start)} (Zurich time) was cancelled,\n"
            "because you did not both agree on the setup 24 hours before the start.\n"
            "Nobody gets points for this.\n\n"
            "You can book or publish a new slot at any time.\n\n"
            "Sankt Ready"
        ),
    )


# Sankt Ready cannot remove a Teams meeting from a calendar (no Graph rights, calendar spike).
TEAMS_MEETING_STAYS = (
    "The Teams meeting for this session stays in your calendar. If you created it, cancel it in "
    "Teams, so it disappears for both of you; otherwise remove it from your calendar.\n"
)


def suspended_cancelled_mail(
    to: str, partner: str, start: datetime, until: datetime, calendar: CalendarPart | None = None
) -> Mail:
    """FR-29: to the suspended student, one per cancelled session, with the end of the
    suspension. ``calendar``: removes the entry (FR-37)."""
    return Mail(
        to=to,
        calendar=calendar,
        subject="Your mock interview was cancelled",
        text=(
            "Hello,\n\n"
            f"your session with {partner} on {_when(start)} (Zurich time) was cancelled,\n"
            f"because your account is suspended until {_when(until)} (Zurich time).\n"
            "Until then you cannot book or publish slots.\n\n"
            "Sankt Ready"
        ),
    )


def suspension_lifted_mail(to: str, blacklist_link: str) -> Mail:
    """FR-27: the suspension is over, once per suspension (jobs.suspension_lifted)."""
    return Mail(
        to=to,
        subject="Your suspension has ended",
        text=(
            "Hello,\n\n"
            "your suspension has ended. You can book and publish slots again.\n\n"
            f"Your points: {blacklist_link}\n\n"
            "Sankt Ready"
        ),
    )


def partner_suspended_mail(
    to: str,
    partner: str,
    start: datetime,
    slot_open: bool,
    teams: bool = False,
    calendar: CalendarPart | None = None,
) -> Mail:
    """FR-29: to the other student. It does not say why: a suspension is nobody else's business,
    only that the session does not take place and gives no points. ``slot_open``: the mail goes
    to the owner of the slot, which can be booked again."""
    after = (
        "Your slot is open again, so someone else can book it.\n"
        if slot_open
        else "You can book another slot at any time.\n"
    )
    if teams:
        after += TEAMS_MEETING_STAYS
    return Mail(
        to=to,
        calendar=calendar,
        subject="Your mock interview was cancelled",
        text=(
            "Hello,\n\n"
            f"your session with {partner} on {_when(start)} (Zurich time) was cancelled,\n"
            f"because {partner} can no longer take part. Nobody gets points for this.\n"
            f"{after}\n"
            "Sankt Ready"
        ),
    )


def booking_cancelled_mail(
    to: str,
    partner: str,
    start: datetime,
    slot_open: bool,
    calendar: CalendarPart | None = None,
    teams: bool = False,
) -> Mail:
    """FR-10: the partner cancelled the session. ``slot_open``: the mail goes to the owner of the
    slot, which can be booked again. ``teams``: the setup has a Teams link, whose meeting stays in
    the calendar (review of the Teams button, CS 1)."""
    after = (
        "Your slot is open again, so someone else can book it.\n"
        if slot_open
        else "You can book another slot at any time.\n"
    )
    if teams:
        after += TEAMS_MEETING_STAYS
    return Mail(
        to=to,
        calendar=calendar,
        subject="Your mock interview was cancelled",
        text=(
            "Hello,\n\n"
            f"{partner} cancelled your session on {_when(start)} (Zurich time).\n"
            f"{after}\n"
            "Sankt Ready"
        ),
    )


def you_cancelled_mail(to: str, partner: str, start: datetime, calendar: CalendarPart) -> Mail:
    """FR-10, FR-37: the one who cancelled gets the cancellation for their own calendar."""
    return Mail(
        to=to,
        subject="You cancelled your mock interview",
        calendar=calendar,
        text=(
            "Hello,\n\n"
            f"you cancelled your session with {partner} on {_when(start)} (Zurich time).\n"
            "The entry is removed from your calendar.\n\n"
            "Sankt Ready"
        ),
    )


def calendar_entry_mail(to: str, partner: str, start: datetime, calendar: CalendarPart) -> Mail:
    """FR-36: invitations by e-mail are on again; the entry of a session booked in the meantime
    (review of PR #14 by CS 2, third round)."""
    return Mail(
        to=to,
        subject=f"In your calendar: mock interview with {partner}",
        calendar=calendar,
        text=(
            "Hello,\n\n"
            "you get your sessions as calendar invitations by e-mail again. This is the entry "
            f"for your session with {partner} on {_when(start)} (Zurich time).\n\n"
            "Sankt Ready"
        ),
    )


def calendar_entry_removed_mail(
    to: str, partner: str, start: datetime, calendar: CalendarPart
) -> Mail:
    """FR-36: invitations by e-mail are off, the feed shows the sessions; the entry from the
    invitation leaves the calendar, so the session is not in it twice."""
    return Mail(
        to=to,
        subject=f"Moved to your calendar feed: mock interview with {partner}",
        calendar=calendar,
        text=(
            "Hello,\n\n"
            f"your session with {partner} on {_when(start)} (Zurich time) still takes place. "
            "You now get your sessions through your Sankt Ready calendar feed, so the entry "
            "from the invitation is removed from your calendar.\n\n"
            "Sankt Ready"
        ),
    )


def _where_in_calendar(calendar: CalendarPart | None) -> str:
    if calendar:
        return "The session is in the calendar invitation of this e-mail."
    return "The session is in your Sankt Ready calendar feed."


def booked_mail(
    to: str, partner: str, start: datetime, link: str, booker: bool, calendar: CalendarPart | None
) -> Mail:
    """FR-7, FR-36: a session was booked; both get the calendar invitation.

    CS 2 (FR-8, NFR-8, package H) may turn this into the confirmation mail of FR-8; it already
    goes out right after the booking, as agreed in the review of PR #5."""
    if booker:
        subject = f"Booked: mock interview with {partner}"
        first = f"you booked a session with {partner} on {_when(start)} (Zurich time)."
    else:
        subject = f"{partner} booked your slot"
        first = f"{partner} booked your slot on {_when(start)} (Zurich time)."
    return Mail(
        to=to,
        subject=subject,
        calendar=calendar,
        text=(
            "Hello,\n\n"
            f"{first}\n"
            f"{_where_in_calendar(calendar)}\n\n"
            "Agree on the setup (online or in person, focus, preparation) here:\n\n"
            f"{link}\n\n"
            "Sankt Ready"
        ),
    )


def setup_changed_mail(
    to: str,
    partner: str,
    start: datetime,
    link: str,
    by_me: bool,
    calendar: CalendarPart | None,
    *,
    first: bool = False,
    draft: bool = False,
    agree_by: datetime | None = None,
) -> Mail:
    """FR-11, FR-12, FR-37: the setup was proposed (``first``) or changed; both get the updated
    calendar entry. The partner is asked to check and agree (the spot CS 2 had marked in
    save_setup), with the FR-12 deadline while it applies. A ``draft`` (no link or place yet)
    cannot be agreed to, so the partner is asked to complete it instead."""
    done = "proposed a setup for" if first else "changed the setup of"
    if by_me:
        subject = "Your calendar entry was updated"
        then = (
            f"It still needs a meeting link or a place before {partner} can agree."
            if draft
            else f"{partner} now has to agree to it."
        )
        body = (
            f"you {done} your session with {partner} on {_when(start)}\n"
            f"(Zurich time). {then} Your calendar entry is updated.\n"
        )
    else:
        if draft:
            subject = f"{partner} started the setup of your mock interview"
            body = (
                f"{partner} started the setup of your session on {_when(start)} (Zurich time).\n"
                "It still needs a meeting link or a place. Add it, or wait for "
                f"{partner}:\n\n{link}\n"
            )
        else:
            subject = f"{partner} {done} your mock interview"
            body = (
                f"{partner} {done} your session on {_when(start)} (Zurich time).\n"
                "Please check it and agree, or change it:\n\n"
                f"{link}\n"
            )
            if agree_by is not None:
                body += (
                    f"\nPlease agree by {_when(agree_by)} (Zurich time). Otherwise the session is\n"
                    "cancelled automatically, without points for anyone.\n"
                )
        if calendar:
            body += "\nYour calendar entry is updated.\n"
    return Mail(
        to=to,
        subject=subject,
        calendar=calendar,
        text=f"Hello,\n\n{body}\nSankt Ready",
    )


if __name__ == "__main__":
    import sys

    logging.basicConfig(level=logging.INFO)
    if len(sys.argv) != 2:
        sys.exit("usage: uv run python -m app.services.email <recipient>")
    settings = get_settings()
    make_sender(settings).send(
        Mail(
            to=sys.argv[1],
            subject="Sankt Ready test e-mail",
            text=(
                "This is a test e-mail from Sankt Ready.\n\n"
                f"Backend: {settings.mail_backend}, sender: {settings.mail_from}\n"
            ),
        )
    )
    print(f"Sent with {settings.mail_backend} to {sys.argv[1]}.")

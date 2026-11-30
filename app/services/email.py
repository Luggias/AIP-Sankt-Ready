"""Sending e-mails behind one interface (CS 1); templates and wording are refined by CS 2.

Backends (``MAIL_BACKEND``):
- ``console``: print the mail to the log (default, nothing leaves the machine)
- ``smtp``: plain SMTP, locally to Mailpit (http://localhost:8025)
- ``brevo``: Brevo HTTP API in production (key only as a secret, NFR-5)

Test mail with the configured backend (e.g. Brevo, with the key in your local .env):

    uv run python -m app.services.email firstname.lastname@student.unisg.ch
"""

import logging
import smtplib
from dataclasses import dataclass
from datetime import datetime
from email.message import EmailMessage
from functools import lru_cache
from typing import Protocol

import httpx

from app.config import Settings, get_settings
from domain.zones import ZURICH

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Mail:
    to: str
    subject: str
    text: str


class EmailSender(Protocol):
    def send(self, mail: Mail) -> None: ...


class ConsoleSender:
    def send(self, mail: Mail) -> None:
        log.warning("E-mail to %s: %s\n%s", mail.to, mail.subject, mail.text)


@dataclass
class SmtpSender:
    host: str
    port: int
    sender: str

    def send(self, mail: Mail) -> None:
        message = EmailMessage()
        message["From"] = self.sender
        message["To"] = mail.to
        message["Subject"] = mail.subject
        message.set_content(mail.text)
        with smtplib.SMTP(self.host, self.port, timeout=10) as smtp:
            smtp.send_message(message)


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
            return SmtpSender(settings.smtp_host, settings.smtp_port, settings.mail_from)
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


def setup_cancelled_mail(to: str, partner: str, start: datetime) -> Mail:
    """FR-12: 24 h before the start, the setup was still not agreed by both."""
    return Mail(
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


FORMAT_NAMES = {
    "case_study": "case study",
    "technical": "technical",
    "personal_fit": "personal fit",
}


@dataclass(frozen=True)
class SessionPlan:
    """What the reminder of FR-9 says about the session. ``agreed``: both agreed to the current
    setup (FR-12). Only then is the place or link in the mail: nobody is sent a link that the
    other has not seen and accepted."""

    format: str
    minutes: int
    agreed: bool
    online: bool = True
    video_call: bool = False
    location: str = ""
    focus: str = ""
    preparation: str = ""


def _where(plan: SessionPlan) -> str:
    if not plan.agreed:
        return (
            "You have not both agreed on the setup yet. Agree on it, or change it, on the\n"
            "session page.\n"
        )
    if plan.video_call:
        lines = ["Online, in the video call of Sankt Ready. Join it from the session page."]
    elif plan.online:
        lines = [f"Online: {plan.location}"]
    else:
        lines = [f"In person: {plan.location}"]
    if plan.focus:
        lines.append(f"Focus: {plan.focus}")
    if plan.preparation:
        lines.append(f"Preparation: {plan.preparation}")
    return "\n".join(lines) + "\n"


def session_reminder_mail(
    to: str, partner: str, start: datetime, plan: SessionPlan, link: str
) -> Mail:
    """FR-9: about 24 h before the start, to each of the two. Not sent for a booking made less
    than 24 h before the start: its booking mail is still fresh (package H, decided 30.11.2026)."""
    kind = FORMAT_NAMES.get(plan.format, plan.format)
    return Mail(
        to=to,
        subject=f"Reminder: your mock interview on {_when(start)}",
        text=(
            "Hello,\n\n"
            f"your {plan.minutes}-minute {kind} session with {partner} starts on\n"
            f"{_when(start)} (Zurich time).\n\n"
            f"{_where(plan)}\n"
            f"Session page: {link}\n\n"
            "If you cannot come, cancel it there as soon as you can, so that\n"
            f"{partner} knows. Cancelling less than 24 hours before the start gives\n"
            "1 blacklist point.\n\n"
            "Sankt Ready"
        ),
    )


# Sankt Ready cannot remove a Teams meeting from a calendar (no Graph rights, calendar spike).
TEAMS_MEETING_STAYS = (
    "The Teams meeting for this session stays in your calendar. If you created it, cancel it in "
    "Teams, so it disappears for both of you; otherwise remove it from your calendar.\n"
)


def suspended_cancelled_mail(to: str, partner: str, start: datetime, until: datetime) -> Mail:
    """FR-29: to the suspended student, one per cancelled session, with the end of the
    suspension."""
    return Mail(
        to=to,
        subject="Your mock interview was cancelled",
        text=(
            "Hello,\n\n"
            f"your session with {partner} on {_when(start)} (Zurich time) was cancelled,\n"
            f"because your account is suspended until {_when(until)} (Zurich time).\n"
            "Until then you cannot book or publish slots.\n\n"
            "Sankt Ready"
        ),
    )


def partner_suspended_mail(
    to: str, partner: str, start: datetime, slot_open: bool, teams: bool = False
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
    to: str, partner: str, start: datetime, slot_open: bool, teams: bool = False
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
        subject="Your mock interview was cancelled",
        text=(
            "Hello,\n\n"
            f"{partner} cancelled your session on {_when(start)} (Zurich time).\n"
            f"{after}\n"
            "Sankt Ready"
        ),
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

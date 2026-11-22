"""Sending e-mails behind one interface (CS 1); templates and wording are refined by CS 2.

Backends (``MAIL_BACKEND``):
- ``console``: print the mail to the log (default, nothing leaves the machine)
- ``smtp``: plain SMTP, locally to Mailpit (http://localhost:8025)
- ``brevo``: Brevo HTTP API in production (key only as a secret, NFR-5)
"""

import logging
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from functools import lru_cache
from typing import Protocol

import httpx

from app.config import Settings, get_settings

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

    def send(self, mail: Mail) -> None:
        response = httpx.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={"api-key": self.api_key, "accept": "application/json"},
            json={
                "sender": {"name": "Sankt Ready", "email": self.sender},
                "to": [{"email": mail.to}],
                "subject": mail.subject,
                "textContent": mail.text,
            },
            timeout=10,
        )
        response.raise_for_status()


def make_sender(settings: Settings) -> EmailSender:
    match settings.mail_backend:
        case "smtp":
            return SmtpSender(settings.smtp_host, settings.smtp_port, settings.mail_from)
        case "brevo":
            return BrevoSender(settings.brevo_api_key, settings.mail_from)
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
            "please confirm your e-mail address to create your Sankt Ready account:\n\n"
            f"{link}\n\n"
            "The link is valid for 24 hours. If you did not sign up, you can ignore this e-mail;\n"
            "your details will then be deleted automatically.\n\n"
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

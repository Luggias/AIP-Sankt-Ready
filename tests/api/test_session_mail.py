"""Limits of the mails about sessions and the SMTP connection (review of PR #14 by CS 2, third
round). Without the database: session_mail.send is called directly, with a mailer that keeps the
mails."""

import ssl

import pytest

from app.services import email, rate_limit, session_mail
from app.services.email import Mail

ANNA, BEN, CARLA = 1, 2, 3
ANNA_MAIL = "anna.muster@student.unisg.ch"


@pytest.fixture(autouse=True)
def fresh_limits():
    for limiter in rate_limit.ALL:
        limiter.reset()


class Mailer:
    def __init__(self) -> None:
        self.mails: list[Mail] = []

    def send(self, mail: Mail) -> None:
        self.mails.append(mail)


def invite(mailer: Mailer, sender: int, to: str = ANNA_MAIL) -> bool:
    mail = Mail(to=to, subject="Your mock interview", text="...")
    return session_mail.send(mailer, mail, sender=sender, kind="invitation", booking_id=sender)


def test_a_partner_cannot_use_up_the_invitations_another_student_gets():
    """Ben saves the setup of his session with Anna again and again: once his mails to Anna are
    at their limit, Anna still gets the invitation when Carla books."""
    mailer = Mailer()
    sent = [invite(mailer, BEN) for _ in range(rate_limit.invitation_mails_by_pair.limit + 5)]
    assert sent.count(True) == rate_limit.invitation_mails_by_pair.limit
    assert invite(mailer, CARLA)


def test_several_partners_together_cannot_flood_one_inbox():
    mailer = Mailer()
    for sender in range(100, 120):
        for _ in range(rate_limit.invitation_mails_by_pair.limit):
            invite(mailer, sender)
    assert len(mailer.mails) == rate_limit.invitation_mails_by_recipient.limit


def test_session_mails_leave_room_for_sign_up_and_reset_mails():
    """They count towards mails_total, but stop at their own cap below it, so registration and
    password reset (which check mails_total) keep working."""
    mailer = Mailer()
    for i in range(rate_limit.session_mails_total.limit + 10):
        invite(mailer, 1000 + i, to=f"student{i}@student.unisg.ch")
    assert len(mailer.mails) == rate_limit.session_mails_total.limit
    assert not rate_limit.mails_total.blocked("all")
    assert rate_limit.mails_total.limit - rate_limit.session_mails_total.limit >= 80


def test_starttls_checks_the_certificate_and_the_host_name(monkeypatch):
    """Without a context smtplib checks neither, and the Brevo login would be readable to anyone
    in between."""
    contexts: list[ssl.SSLContext | None] = []

    class Smtp:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc) -> None:
            pass

        def starttls(self, context=None) -> None:
            contexts.append(context)

        def login(self, user, password) -> None:
            pass

        def send_message(self, message) -> None:
            pass

    monkeypatch.setattr(email.smtplib, "SMTP", Smtp)
    sender = email.SmtpSender("smtp.example.ch", 587, "noreply@example.ch", "u", "p", True)
    sender.send(Mail(to=ANNA_MAIL, subject="Hi", text="..."))
    [context] = contexts
    assert context is not None
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname

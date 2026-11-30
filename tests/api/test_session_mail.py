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


# --- Fourth round ---------------------------------------------------------------------------


def cancel(mailer: Mailer, sender: int, removal: bool, to: str = ANNA_MAIL) -> bool:
    mail = Mail(to=to, subject="Your mock interview was cancelled", text="...")
    return session_mail.send(
        mailer, mail, sender=sender, kind="cancel", booking_id=sender, removal=removal
    )


def test_one_student_causes_at_most_20_session_mails_a_day_also_to_themselves():
    """Several accounts booking each other used up the cap for everyone; now one account can
    use only a tenth of it."""
    mailer = Mailer()
    for i in range(30):
        invite(mailer, BEN, to=f"student{i}@student.unisg.ch")
    assert len(mailer.mails) == rate_limit.session_mails_by_sender.limit == 20
    assert rate_limit.session_mails_by_sender.limit * 10 == rate_limit.session_mails_total.limit


def test_removing_an_entry_is_not_held_back_by_the_limits_of_one_student():
    """The invitation went out, so the cancellation that removes its entry must as well,
    otherwise the session stays in the calendar for good."""
    mailer = Mailer()
    for i in range(rate_limit.session_mails_by_sender.limit):  # Ben's mails of the day
        assert invite(mailer, BEN, to=f"student{i}@student.unisg.ch")
    assert not cancel(mailer, BEN, removal=False)
    assert cancel(mailer, BEN, removal=True)


def test_fr10_one_student_cannot_send_more_than_10_cancellation_mails_to_others_a_day():
    """Ben cancels 11 sessions with 11 different partners, none with an entry to remove: the
    eleventh gets no mail. (Moved from test_cancel.py: there every booking now brings entries,
    whose removals are paid ahead, fifth round.)"""
    mailer = Mailer()
    sent = [cancel(mailer, BEN, removal=False, to=f"owner{i}@student.unisg.ch") for i in range(11)]
    assert sent.count(True) == rate_limit.cancel_mails_by_sender.limit == 10


# --- Fifth round ----------------------------------------------------------------------------


def entry(mailer: Mailer, sender: int, i: int) -> bool:
    """A booking invitation that brings an entry (and pays its removal ahead)."""
    mail = Mail(to=f"student{i}@student.unisg.ch", subject="Your mock interview", text="...")
    return session_mail.send(
        mailer, mail, sender=sender, kind="invitation", booking_id=i, entry=True
    )


def resend(mailer: Mailer, sender: int, i: int, removal: bool) -> bool:
    mail = Mail(to=ANNA_MAIL, subject="In your calendar", text="...")
    return session_mail.send(
        mailer,
        mail,
        sender=sender,
        kind="resend",
        booking_id=i,
        own=True,
        removal=removal,
        entry=not removal,
    )


def test_one_account_causes_at_most_20_session_mails_a_day_removals_included():
    """CS 2's two loops together: turning invitations on and off, and booking and cancelling.
    An entry counts twice and pays its removal, so one account causes at most 20 mails, and it
    takes 10 accounts to use up the cap of 200."""
    per_account = []
    for account in range(10):
        mailer = Mailer()
        sender = 100 + account
        for i in range(30):  # turning on: an entry each, then off: its removal
            if resend(mailer, sender, i, removal=False):
                resend(mailer, sender, i, removal=True)
        for i in range(30):  # booking: an entry for the partner, then cancelling: its removal
            if entry(mailer, sender, 1000 * account + i):
                cancel(mailer, sender, removal=True, to=f"student{1000 * account + i}@x.ch")
        per_account.append(len(mailer.mails))
    assert per_account == [20] * 10
    assert rate_limit.session_mails_total.blocked("all")
    # The removals of the entries that went out are paid already: they still go.
    assert cancel(Mailer(), 999, removal=True)


def test_resent_entries_count_on_the_own_limit_and_pay_their_removal():
    mailer = Mailer()
    resent = [resend(mailer, ANNA, i, removal=False) for i in range(25)]
    assert resent.count(True) == rate_limit.session_mails_by_sender.limit // 2 == 10
    assert not invite(mailer, ANNA)  # her own mails of the day are used up
    assert all(resend(mailer, ANNA, i, removal=True) for i in range(10))  # paid ahead


def test_a_weighted_hit_counts_twice_or_not_at_all():
    limiter = rate_limit.RateLimiter(3, 60)
    assert rate_limit.try_hit_all((limiter, "a", 2))
    assert not rate_limit.try_hit_all((limiter, "a", 2))  # 2 + 2 > 3, nothing counted
    assert rate_limit.try_hit_all((limiter, "a"))
    assert limiter.blocked("a")

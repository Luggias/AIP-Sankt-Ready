"""Limits of the mails about sessions and the SMTP connection (review of PR #14 by CS 2, third
round). Without the database: session_mail.send is called directly, with a mailer that keeps the
mails."""

import ssl

import pytest

from app.services import email, rate_limit, session_mail
from app.services.email import CalendarPart, Mail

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


def test_session_mails_leave_room_for_mails_that_must_go_out():
    """They count towards mails_total, but stop at their own cap below it, so cancellations shortly
    before the start keep room (#32: sign-up and reset have a cap of their own). The mails
    students cause stop at 90 of the 120, so FR-12 keeps 30 (fourth review of PR #35 by CS 2)."""
    mailer = Mailer()
    for i in range(rate_limit.session_mails_total.limit + 10):
        invite(mailer, 1000 + i, to=f"student{i}@student.unisg.ch")
    assert len(mailer.mails) == rate_limit.student_session_mails_total.limit == 90
    assert rate_limit.session_mails_total.left("all") == 30
    assert not rate_limit.mails_total.blocked("all")
    assert rate_limit.mails_total.limit - rate_limit.session_mails_total.limit >= 40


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


def test_over_the_brevo_api_the_mail_keeps_its_text_part(monkeypatch):
    """With text alone Brevo turned the mail into HTML only, its tracking pixel first; Apple
    Calendar made the notes of the entry from that, with "[https://…sendibt3.com/tr/op/…]" above
    "Hello" (10.12.2026). With an HTML part of our own the text stays as written. For every mail,
    not only invitations (review of #84 by CS 1)."""
    sent = {}

    class Response:
        is_error = False

        def raise_for_status(self):
            pass

    def post(url, headers, json, timeout):
        sent.update(json)
        return Response()

    monkeypatch.setattr(email.httpx, "post", post)
    text = "Hello,\n\n<b>Anna</b> & Ben: https://sanktready.ch/sessions/2"
    email.BrevoSender("key", "noreply@example.org").send(Mail(ANNA_MAIL, "Hi", text))
    assert sent["textContent"] == text
    html = sent["htmlContent"]
    assert "&lt;b&gt;Anna&lt;/b&gt; &amp; Ben" in html  # escaped, not markup
    assert "Hello,<br><br>&lt;b&gt;" in html  # the line breaks as in the text, once each
    assert "\n" not in html


def test_the_html_part_keeps_the_indentation_without_the_style():
    """The Gmail app ignores pre-wrap with other accounts, and with it leading spaces (review of
    #84 by CS 1). Spaces within a line stay as they are."""
    html = email.html_body("Preparation:\n  > Case <A>\n  >  two  spaces")
    assert (
        "Preparation:<br>&nbsp;&nbsp;&gt; Case &lt;A&gt;<br>&nbsp;&nbsp;&gt;  two  spaces" in html
    )


# --- Fourth round ---------------------------------------------------------------------------


REMOVAL = CalendarPart(method="CANCEL", ics="BEGIN:VCALENDAR\r\nMETHOD:CANCEL\r\nEND:VCALENDAR\r\n")


def removals(mailer: Mailer) -> int:
    return sum(mail.calendar is not None for mail in mailer.mails)


def cancel(mailer: Mailer, sender: int, removal: bool, to: str = ANNA_MAIL) -> bool:
    calendar = REMOVAL if removal else None
    mail = Mail(to=to, subject="Your mock interview was cancelled", text="...", calendar=calendar)
    return session_mail.send(
        mailer, mail, sender=sender, kind="cancel", booking_id=sender, removal=removal
    )


def test_one_student_causes_at_most_30_session_mails_a_day_also_to_themselves():
    """Several accounts booking each other used up the cap for everyone; now one account can
    use only a quarter of it (fourth round, 30 since the sixth; a fifth before #32)."""
    mailer = Mailer()
    for i in range(40):
        invite(mailer, BEN, to=f"student{i}@student.unisg.ch")
    assert len(mailer.mails) == rate_limit.session_mails_by_sender.limit == 30
    assert rate_limit.session_mails_by_sender.limit * 4 <= rate_limit.session_mails_total.limit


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


def test_session_mails_and_removals_together_leave_40_for_mails_that_must_go_out():
    """CS 2's two loops, turning invitations on and off and booking and cancelling, by 20
    accounts: an entry counts twice on the account, removals stop at their own cap, and 40 stay
    for cancellations shortly before the start and the tick's mails (fifth and sixth round; #32:
    sign-up and reset have their 80 apart), and 30 of the session mails for FR-12 (fourth review
    of PR #35 by CS 2)."""
    sent, first = 0, None
    for account in range(20):
        mailer = Mailer()
        sender = 100 + account
        for i in range(30):  # turning on: an entry each, then off: its removal
            if resend(mailer, sender, i, removal=False):
                resend(mailer, sender, i, removal=True)
        for i in range(30):  # booking: an entry for the partner, then cancelling: its removal
            if entry(mailer, sender, 1000 * account + i):
                cancel(mailer, sender, removal=True, to=f"student{1000 * account + i}@x.ch")
        sent += len(mailer.mails)
        first = first if first is not None else len(mailer.mails)
    assert first == 30  # 15 entries (30 on the limit) and their 15 removals
    assert (
        sent == rate_limit.student_session_mails_total.limit + rate_limit.removal_mails_total.limit
    )
    assert rate_limit.mails_total.left("all") == rate_limit.mails_total.limit - sent == 40 + 30
    assert rate_limit.session_mails_total.left("all") == 30
    assert not rate_limit.mails_total.blocked("all")


def test_removals_gathered_over_days_stop_at_their_own_cap():
    """Entries collected over two weeks, removed in one day, must not use up the day's mails
    (sixth round)."""
    mailer = Mailer()
    sent = [cancel(mailer, 100 + i, removal=True, to=f"s{i}@x.ch") for i in range(60)]
    # Eighth round: over the cap the cancellation still goes, only without the removal; on the
    # session limits, not the urgent ones (fourth review of PR #35 by CS 2: there it took the 15
    # that a cancellation 30 hours ahead needs).
    assert removals(mailer) == rate_limit.removal_mails_total.limit == 40
    assert sent.count(True) == len(mailer.mails) == 60
    assert rate_limit.free_urgent_mails_total.left("all") == 15
    assert rate_limit.urgent_mails_total.left("all") == 25
    assert invite(mailer, BEN)  # the other session mails are not touched
    late = Mail(to=ANNA_MAIL, subject="Your mock interview was cancelled", text="...")
    assert session_mail.send(mailer, late, sender=BEN, kind="cancel", booking_id=1, always=True)


def test_35_cancellations_without_a_point_leave_10_of_the_25_for_one_with_a_point():
    """Third review of PR #35 by CS 2: free cancellations 24 to 48 hours ahead filled the 25 (5
    accounts with 5 each, every day), and a cancellation 3 hours ahead, which costs a point, did
    not reach the partner. Now the free ones stop at 15."""
    mailer = Mailer()

    def late(sender: int, i: int, always=False):
        mail = Mail(to=f"p{sender}-{i}@x.ch", subject="Your mock interview was cancelled", text="")
        return session_mail.send(
            mailer, mail, sender=sender, kind="cancel", booking_id=i, urgent=True, always=always
        )

    free = [late(100 + account, i) for account in range(5) for i in range(5)]
    assert free.count(True) == rate_limit.free_urgent_mails_total.limit == 15
    with_a_point = [late(200 + i, i, always=True) for i in range(12)]
    assert with_a_point.count(True) == rate_limit.urgent_mails_total.limit - 15 == 10


def test_a_cancellation_shortly_before_reaches_the_partner_within_the_own_limit():
    """Within 48 hours past the partner's inbox limit (review of PR #13); without a point it
    still counts on the canceller's own limit, so it cannot be repeated without end (sixth
    round; 5 since the review of PR #35, urgent_mails_by_sender). With a point it goes."""
    mailer = Mailer()
    for _ in range(rate_limit.cancel_mails_by_recipient.limit):
        rate_limit.cancel_mails_by_recipient.hit(ANNA_MAIL)

    def late(urgent=False, always=False):
        mail = Mail(to=ANNA_MAIL, subject="Your mock interview was cancelled", text="...")
        return session_mail.send(
            mailer, mail, sender=BEN, kind="cancel", booking_id=1, urgent=urgent, always=always
        )

    assert not late()  # Anna's inbox is at its limit
    sent = [late(urgent=True) for _ in range(40)]
    assert sent.count(True) == rate_limit.urgent_mails_by_sender.limit == 5
    assert late(always=True)


def test_resent_entries_count_on_the_own_limit_and_pay_their_removal():
    """15 a day with 30 on the limit (docs/calendar.md)."""
    mailer = Mailer()
    resent = [resend(mailer, ANNA, i, removal=False) for i in range(25)]
    assert resent.count(True) == rate_limit.session_mails_by_sender.limit // 2 == 15
    assert not invite(mailer, ANNA)  # her own mails of the day are used up
    assert all(resend(mailer, ANNA, i, removal=True) for i in range(10))  # paid ahead


def test_a_weighted_hit_counts_twice_or_not_at_all():
    limiter = rate_limit.RateLimiter(3, 60)
    assert rate_limit.try_hit_all((limiter, "a", 2))
    assert not rate_limit.try_hit_all((limiter, "a", 2))  # 2 + 2 > 3, nothing counted
    assert rate_limit.try_hit_all((limiter, "a"))
    assert limiter.blocked("a")


# --- Seventh round --------------------------------------------------------------------------


def test_a_cancellation_shortly_before_that_removes_an_entry_still_reaches_the_partner():
    """Before, removal came first: with the 40 removals of the day used up by others, the
    partner got nothing (urgent + removal + full cap)."""
    for _ in range(rate_limit.removal_mails_total.limit):
        rate_limit.removal_mails_total.hit("all")
    mail = Mail(to=ANNA_MAIL, subject="Your mock interview was cancelled", text="...")
    assert session_mail.send(
        Mailer(), mail, sender=BEN, kind="cancel", booking_id=1, urgent=True, removal=True
    )


def test_removals_count_on_the_student_who_causes_them():
    """So two or three accounts cannot use up the 40 removals of the day for everyone."""
    mailer = Mailer()
    for i in range(20):
        cancel(mailer, BEN, removal=True, to=f"s{i}@x.ch")
    assert removals(mailer) == rate_limit.removal_mails_by_sender.limit == 15
    assert cancel(mailer, CARLA, removal=True)  # the others still have theirs
    assert mailer.mails[-1].calendar is not None


# --- Eighth round ---------------------------------------------------------------------------


def test_a_removal_alone_is_skipped_over_the_cap_a_cancellation_goes_without_it():
    """The own removal and the one after turning invitations off have nothing else to say."""
    for _ in range(rate_limit.removal_mails_total.limit):
        rate_limit.removal_mails_total.hit("all")
    mailer = Mailer()
    own = Mail(to=ANNA_MAIL, subject="You cancelled", text="...", calendar=REMOVAL)
    assert not session_mail.send(
        mailer, own, sender=ANNA, kind="cancel", booking_id=1, own=True, removal=True
    )
    assert not resend(mailer, ANNA, 1, removal=True)
    assert cancel(mailer, BEN, removal=True)
    [mail] = mailer.mails
    assert mail.calendar is None and mail.to == ANNA_MAIL


# --- #32 (from the ninth round) -------------------------------------------------------------


def fill(limiter: rate_limit.RateLimiter, key: str = "all") -> None:
    for _ in range(limiter.limit):
        limiter.hit(key)


def test_32_the_mails_that_must_go_out_stop_at_200_too():
    """Before, a cancellation with a point counted on mails_total only and always went: with sign-up
    and reset on their own 80, 280 + 80 = 360 mails in one day. Now mails_total is a hard 200 for
    every mail but sign-up and reset, so the two together stay at 280."""
    mailer = Mailer()
    for _ in range(rate_limit.mails_total.limit - 10):  # the day's other mails
        rate_limit.mails_total.hit("all")
    sent = [with_point(mailer, i) for i in range(20)]
    assert sent.count(True) == 10
    assert rate_limit.mails_total.limit == 200
    assert rate_limit.mails_total.limit + rate_limit.account_mails_total.limit == 280


def with_point(mailer: Mailer, i: int) -> bool:
    mail = Mail(to=f"s{i}@x.ch", subject="Your mock interview was cancelled", text="...")
    return session_mail.send(mailer, mail, sender=i, kind="cancel", booking_id=i, always=True)


def late(mailer: Mailer, sender: int, i: int = 0) -> bool:
    mail = Mail(to=f"s{i}@x.ch", subject="Your mock interview was cancelled", text="...")
    return session_mail.send(mailer, mail, sender=sender, kind="cancel", booking_id=i, urgent=True)


def test_35_students_cannot_use_up_the_mails_of_the_tick():
    """Review of PR #35 by CS 2: 7 accounts that cancelled 24 to 48 hours ahead, for free, filled
    the 200, and then no mail of the tick went. Now urgent and pointed cancellations stop at 25,
    and with the 120 + 40 the tick keeps 15 that no student can fill."""
    mailer = Mailer()
    fill(rate_limit.session_mails_total)
    fill(rate_limit.removal_mails_total)
    for _ in range(rate_limit.session_mails_total.limit + rate_limit.removal_mails_total.limit):
        rate_limit.mails_total.hit("all")  # a full day of the other mails
    sent = [late(mailer, sender, i) for sender in range(100, 110) for i in range(5)]
    sent += [with_point(mailer, 200 + i) for i in range(10)]
    assert sent.count(True) == rate_limit.urgent_mails_total.limit == 25
    assert rate_limit.mails_total.left("all") == 15
    assert (
        rate_limit.session_mails_total.limit
        + rate_limit.removal_mails_total.limit
        + rate_limit.urgent_mails_total.limit
        == rate_limit.mails_total.limit - 15
    )


def test_35_one_account_has_5_free_cancellations_shortly_before_a_day():
    """A cancellation 24 to 48 hours ahead costs no point: 5 a day per account, so it takes 5
    accounts to fill the 25. Not on the 30 of the account, which bookings may have used."""
    mailer = Mailer()
    fill(rate_limit.session_mails_by_sender, str(BEN))  # Ben booked a lot today
    sent = [late(mailer, BEN, i) for i in range(10)]
    assert sent.count(True) == rate_limit.urgent_mails_by_sender.limit == 5
    assert late(mailer, CARLA)


def test_32_a_cancellation_over_the_removal_caps_still_reaches_the_partner():
    """More than 48 h before the start, with the removals (3 accounts x 15) used up by others, the
    cancellation goes without its calendar part and says to delete the entry. On the session
    limits (fourth review of PR #35 by CS 2): on the urgent ones (review of PR #35), a few accounts
    that filled the removals moved their cancellations weeks ahead onto the 15 free urgent mails.
    With the session limits full as well it is skipped: the pages show it."""
    fill(rate_limit.removal_mails_total)
    mailer = Mailer()
    text = "Hello,\n\nBen cancelled your session.\n\nSankt Ready"
    mail = Mail(
        to=ANNA_MAIL, subject="Your mock interview was cancelled", text=text, calendar=REMOVAL
    )
    assert session_mail.send(mailer, mail, sender=BEN, kind="cancel", booking_id=1, removal=True)
    [sent] = mailer.mails
    assert sent.calendar is None
    assert sent.text == (
        "Hello,\n\nBen cancelled your session.\n\n" + email.ENTRY_LEFT + "\n\nSankt Ready"
    )
    assert rate_limit.session_mails_by_sender.left(str(BEN)) == 29  # on Ben's own 30
    assert rate_limit.urgent_mails_total.left("all") == 25
    assert rate_limit.free_urgent_mails_total.left("all") == 15

    fill(rate_limit.session_mails_total)
    assert not session_mail.send(
        mailer, mail, sender=BEN, kind="cancel", booking_id=2, removal=True
    )
    assert len(mailer.mails) == 1


def test_32_without_its_calendar_part_a_mail_says_to_delete_the_entry():
    """Point 4: the entry stays in the calendar for good, so the mail asks to delete it."""
    plain = Mail(to=ANNA_MAIL, subject="Cancelled", text="no signature", calendar=REMOVAL)
    assert email.without_entry(plain).text == "no signature\n\n" + email.ENTRY_LEFT
    assert email.without_entry(plain).calendar is None

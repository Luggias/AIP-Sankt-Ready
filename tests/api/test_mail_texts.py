"""Package H (CS 2): the booking confirmation of FR-8 (NFR-8: right away, not through the tick),
the filtered partner name in every session mail, and the mail when a connected calendar has not
been read for 24 h (idea of CS 2 for #24)."""

from datetime import UTC, datetime, timedelta
from itertools import product

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import app.models as m
from app.main import app
from app.services import email, jobs, rate_limit
from app.services.email import (
    CalendarPart,
    booked_mail,
    booking_cancelled_mail,
    calendar_entry_mail,
    calendar_entry_removed_mail,
    setup_changed_mail,
    setup_reminder_mail,
)
from tests.api.conftest import Outbox, sign_up
from tests.api.test_setup_deadline import quarter_hour

BEN = "ben.beispiel@student.unisg.ch"


def publish_and_book(client: TestClient, outbox: Outbox, after: timedelta) -> tuple[int, list]:
    """Anna (client) publishes, Ben books; returns the booking id and the mails of the booking,
    taken right after the request: NFR-8, they go out in book() itself."""
    sign_up(client, outbox)
    ben = TestClient(app)
    sign_up(ben, outbox, BEN, name="Ben Beispiel")
    start = quarter_hour(after)
    body = {"start": start.isoformat(), "format": "personal_fit", "duration_minutes": 45}
    slot = client.post("/api/slots", json=body | {"online": True}).json()
    outbox.mails.clear()
    booking = ben.post("/api/bookings", json={"slot_id": slot["id"]}).json()
    return booking["id"], list(outbox.mails)


def to(mails: list, address: str):
    return next(mail for mail in mails if mail.to == address)


def test_fr8_both_get_the_confirmation_right_away(client: TestClient, outbox: Outbox):
    """FR-8, NFR-8: no tick ran, the confirmation to both is already out, with what was booked,
    what comes next, the FR-12 deadline and what cancelling costs."""
    booking_id, mails = publish_and_book(client, outbox, timedelta(days=5))
    assert sorted(mail.to for mail in mails) == ["anna.muster@student.unisg.ch", BEN]
    ben, anna = to(mails, BEN), to(mails, "anna.muster@student.unisg.ch")
    assert ben.subject == "Booked: mock interview with Anna Muster"
    assert "you booked a 45-minute personal fit session with Anna Muster on" in " ".join(
        ben.text.split()
    )
    assert anna.subject == "Ben Beispiel booked your slot"
    assert "Ben Beispiel booked your slot: a 45-minute personal fit session on" in " ".join(
        anna.text.split()
    )
    for mail in mails:
        assert f"/sessions/{booking_id}" in mail.text
        assert "Please agree by" in mail.text  # FR-12 applies: booked 5 days ahead
        assert "Cancelling is free until" in " ".join(mail.text.split())  # FR-10, actual time
        assert all(len(line) <= 72 for line in mail.text.splitlines()[2:]), mail.text


def test_fr8_no_deadline_in_the_confirmation_when_fr12_does_not_apply(
    client: TestClient, outbox: Outbox
):
    """Booked 20 h ahead: FR-12 has no deadline (rules.setup_deadline), so the mail names none."""
    _, mails = publish_and_book(client, outbox, timedelta(hours=20))
    assert len(mails) == 2
    assert all("Please agree by" not in mail.text for mail in mails)
    # and there is no free window: cancelling costs a point right away (FR-10)
    flat = [" ".join(mail.text.split()) for mail in mails]  # wrapped at 72, wherever
    assert all("cancelling now gives you 1 blacklist point" in text for text in flat)
    assert all("is free until" not in text for text in flat)


def test_fr8_the_name_is_filtered_in_the_calendar_invitation_too(
    client: TestClient, db: Session, outbox: Outbox
):
    """#32: the invitation in the same mail (SUMMARY, alarm) shows the name next to the subject;
    calendar.entry filters it once for mails, invitations and the feed."""
    sign_up(client, outbox)
    profile = db.query(m.Profile).one()
    profile.name = "Anna\u202e Muster\u200b"
    db.commit()
    ben = TestClient(app)
    sign_up(ben, outbox, BEN, name="Ben Beispiel")
    start = quarter_hour(timedelta(days=5))
    body = {"start": start.isoformat(), "format": "technical", "duration_minutes": 60}
    slot = client.post("/api/slots", json=body | {"online": True}).json()
    outbox.mails.clear()
    ben.post("/api/bookings", json={"slot_id": slot["id"]})
    mail = to(outbox.mails, BEN)
    assert mail.calendar is not None
    ics = mail.calendar.ics
    assert "Mock interview with Anna Muster" in ics
    assert all(c not in ics + mail.subject + mail.text for c in "\u202e\u200b")


def test_session_mails_show_only_visible_characters_of_the_name():
    """#32: the name is the partner's own text; a bidi override or invisible characters must not
    reach the subject or the text of any session mail."""
    start = datetime(2026, 12, 3, 13, 0, tzinfo=UTC)
    name = "Ben‮ Beispiel​ㅤ"
    for mail in (
        setup_reminder_mail("a@x.ch", name, start, "https://x/s/1"),
        booking_cancelled_mail("a@x.ch", name, start, slot_open=True),
    ):
        assert "Ben Beispiel" in mail.text
        assert all(c not in mail.text + mail.subject for c in "‮​ㅤ")


# --- The mail when the connected calendar has not been read for 24 h -------------------------


def failing_calendar(
    db: Session, client: TestClient, outbox: Outbox, hours: float = 25, name: str | None = None
) -> m.CalendarSource:
    sign_up(client, outbox)
    student = db.query(m.User).one()
    now = datetime.now(UTC)
    source = m.CalendarSource(
        student_id=student.id,
        url="https://calendar.example/feed.ics",
        name=name,
        connected_at=now - timedelta(days=3),
        synced_at=now - timedelta(hours=hours),
        error="The calendar server is too slow. Try again later.",
    )
    db.add(source)
    db.commit()
    outbox.mails.clear()
    return source


def failing_mails(db: Session, outbox: Outbox, now: datetime | None = None) -> int:
    counts = jobs.calendar_failing_mails(db, now or datetime.now(UTC), outbox)
    return counts["calendar_failing_mails"]


def test_calendar_not_read_for_24_hours_one_mail(db: Session, client: TestClient, outbox: Outbox):
    failing_calendar(db, client, outbox)
    assert failing_mails(db, outbox) == 1
    (mail,) = outbox.mails
    assert mail.to == "anna.muster@student.unisg.ch"
    assert mail.subject == "Your calendar could not be read"
    assert "> calendar.example\n" in mail.text  # without a name: the host of the link (#50)
    assert "> The calendar server is too slow. Try again later." in mail.text
    assert "/calendar" in mail.text
    assert "feed.ics" not in mail.text  # the host only, never the link (review of #60 by CS 2)
    assert all(len(line) <= 72 for line in mail.text.splitlines())
    assert failing_mails(db, outbox) == 0  # once per failure
    assert len(outbox.mails) == 1


def test_50_the_mail_names_the_failing_calendars_all_in_one(
    db: Session, client: TestClient, outbox: Outbox
):
    """#50: with several calendars the mail says which, as the student named them (quoted: it is
    their own text); one that works is not in it. Review of #60 by CS 2: one mail for all of
    them, in the order of the calendar page, counted once on the 20 a day; never a link."""
    uni = failing_calendar(db, client, outbox, name="Uni")
    now = datetime.now(UTC)
    for url, name, error in (
        ("https://calendar.example/work.ics", "Work", "The calendar could not be loaded."),
        ("https://calendar.example/club.ics", "Club", None),
    ):
        db.add(
            m.CalendarSource(
                student_id=uni.student_id,
                url=url,
                name=name,
                connected_at=now - timedelta(days=3),
                synced_at=now - timedelta(hours=30),
                error=error,
            )
        )
    db.commit()
    cap = rate_limit.calendar_mails_total
    cap.reset()
    assert failing_mails(db, outbox) == 1
    (mail,) = outbox.mails
    assert mail.subject == "Your calendars could not be read"
    named = [n for n in ("Uni", "Work", "Club") if f"> {n}\n" in mail.text]
    assert named == ["Uni", "Work"]
    assert mail.text.index("> Uni\n") < mail.text.index("> Work\n")  # as on the calendar page
    assert "> The calendar could not be loaded." in mail.text
    assert "calendar.example/" not in mail.text  # no link, also not the host's
    assert all(len(line) <= 72 for line in mail.text.splitlines())
    assert cap.left("all") == cap.limit - 1
    assert failing_mails(db, outbox) == 0  # both are marked


def test_60_the_mail_names_also_the_calendars_that_fail_for_less_than_a_day(
    db: Session, client: TestClient, outbox: Outbox
):
    """Re-review of #60 by CS 2: Uni failing for 30 hours and Work for 6 gave two mails, and the
    second did not name Uni. Now the first names both and marks both, so Work sends no mail of
    its own a day later; a later failure of Club names the two again while they still fail."""
    uni = failing_calendar(db, client, outbox, hours=30, name="Uni")
    now = datetime.now(UTC)
    work, club = (
        m.CalendarSource(
            student_id=uni.student_id,
            url=f"https://calendar.example/{name.lower()}.ics",
            name=name,
            connected_at=now - timedelta(days=3),
            synced_at=now - timedelta(hours=hours),
            error=error,
        )
        for name, hours, error in (
            ("Work", 6, "The calendar could not be loaded."),
            ("Club", 0.1, None),
        )
    )
    db.add_all([work, club])
    db.commit()
    rate_limit.calendar_mails_total.reset()

    def named(mail) -> list[str]:
        return [n for n in ("Uni", "Work", "Club") if f"> {n}\n" in mail.text]

    assert failing_mails(db, outbox, now) == 1
    (first,) = outbox.mails
    assert named(first) == ["Uni", "Work"]
    assert "Sankt Ready cannot read these connected calendars at the moment:" in first.text
    assert failing_mails(db, outbox, now + timedelta(hours=20)) == 0  # Work: a day now, told
    club.error = "The calendar server answered 404. Is the calendar still published?"
    db.commit()
    assert failing_mails(db, outbox, now + timedelta(hours=25)) == 1
    assert named(outbox.mails[1]) == ["Uni", "Work", "Club"]
    assert failing_mails(db, outbox, now + timedelta(hours=25)) == 0


def test_calendar_not_read_for_less_than_24_hours_no_mail(
    db: Session, client: TestClient, outbox: Outbox
):
    failing_calendar(db, client, outbox, hours=23)
    assert failing_mails(db, outbox) == 0


def test_calendar_a_new_failure_after_a_good_read_gets_a_new_mail(
    db: Session, client: TestClient, outbox: Outbox
):
    source = failing_calendar(db, client, outbox)
    assert failing_mails(db, outbox) == 1
    later = datetime.now(UTC) + timedelta(days=2)
    source.synced_at = later - timedelta(hours=26)  # read once more, then failing again
    db.commit()
    assert failing_mails(db, outbox, later) == 1
    assert len(outbox.mails) == 2


def test_calendar_disconnected_gets_no_mail(db: Session, client: TestClient, outbox: Outbox):
    source = failing_calendar(db, client, outbox)
    db.delete(source)
    db.commit()
    assert failing_mails(db, outbox) == 0


def test_calendar_mail_waits_for_the_mail_budget(db: Session, client: TestClient, outbox: Outbox):
    """Over the budget it is not marked, so the next tick sends it."""
    source = failing_calendar(db, client, outbox)
    total = rate_limit.session_mails_total
    total.reset()
    for _ in range(total.limit):
        total.hit("all")
    assert failing_mails(db, outbox) == 0
    db.refresh(source)
    assert source.failing_mailed_at is None
    total.reset()
    assert failing_mails(db, outbox) == 1


def test_calendar_mail_runs_in_the_tick(client: TestClient):
    from app.config import get_settings

    secret = get_settings().tick_secret
    counts = client.post("/internal/tick", headers={"X-Tick-Secret": secret}).json()
    assert counts["calendar_failing_mails"] == 0


def test_calendar_mails_have_a_daily_cap_of_their_own(
    db: Session, client: TestClient, outbox: Outbox
):
    """Security review of package H, part 2: an outage of one provider fails every calendar at
    once; at most calendar_mails_total of these mails a day, the rest waits."""
    source = failing_calendar(db, client, outbox)
    cap = rate_limit.calendar_mails_total
    cap.reset()
    for _ in range(cap.limit):
        cap.hit("all")
    assert failing_mails(db, outbox) == 0
    db.refresh(source)
    assert source.failing_mailed_at is None


def test_calendar_mails_leave_room_for_mails_that_are_not_tried_again(
    db: Session, client: TestClient, outbox: Outbox
):
    """Code review of package H, part 2: like FR-9, the KEEP_FOR_OTHERS session mails stay free."""
    failing_calendar(db, client, outbox)
    total = rate_limit.session_mails_total
    total.reset()
    for _ in range(total.limit - jobs.KEEP_FOR_OTHERS):
        total.hit("all")
    assert failing_mails(db, outbox) == 0
    total.reset()
    assert failing_mails(db, outbox) == 1


def test_calendar_mail_marks_the_failure_not_the_tick(
    db: Session, client: TestClient, outbox: Outbox
):
    """Code review of package H, part 2: the mark is the failure's last good read, so a good
    read stored later by another tick starts a new failure, whatever the tick's time was."""
    source = failing_calendar(db, client, outbox)
    assert failing_mails(db, outbox) == 1
    db.refresh(source)
    assert source.failing_mailed_at == source.synced_at


def test_fr8_double_names_are_not_cut_at_the_hyphen():
    """Review of #33 by CS 1: the confirmation wraps at 72, but not at hyphens or inside words."""
    start = datetime(2026, 12, 3, 13, 0, tzinfo=UTC)
    mail = booked_mail(
        "a@x.ch",
        "Anna-Lena Müller-Lüdenscheidt",
        start,
        "https://x/sessions/1",
        True,
        None,
        minutes=45,
        format="personal_fit",
        agree_by=None,
        free_until=start - timedelta(hours=24),
        now=start - timedelta(days=5),
    )
    words = mail.text.split()
    assert "Müller-Lüdenscheidt" in words and "45-minute" in words
    assert all(not line.endswith("-") for line in mail.text.splitlines())


def test_calendar_mails_go_to_the_oldest_failures_first(
    db: Session, client: TestClient, outbox: Outbox
):
    """Review of #33 by CS 1: when the 20 a day run out, the oldest failures get the mail. Ben's
    row is added second (later in the table) but has the older failure, so he must come first."""
    failing_calendar(db, client, outbox, hours=25)
    ben = TestClient(app)
    sign_up(ben, outbox, BEN, name="Ben Beispiel")
    ben_id = db.query(m.User).filter_by(email=BEN).one().id
    now = datetime.now(UTC)
    db.add(
        m.CalendarSource(
            student_id=ben_id,
            url="https://calendar.example/ben.ics",
            connected_at=now - timedelta(days=5),
            synced_at=now - timedelta(hours=50),
            error="The calendar server is too slow. Try again later.",
        )
    )
    db.commit()
    outbox.mails.clear()
    cap = rate_limit.calendar_mails_total
    cap.reset()
    for _ in range(cap.limit - 1):
        cap.hit("all")
    assert failing_mails(db, outbox) == 1
    (mail,) = outbox.mails
    assert mail.to == BEN


def test_35_a_name_from_before_the_rule_shows_as_your_partner():
    """Review of PR #35 by CS 2: names stored before the rule of the profile are not changed, so
    mails check them with the same rule (names.py) and fall back to "your partner"."""
    from app.services.email import visible_name

    assert visible_name("Anna Muster") == "Anna Muster"
    assert visible_name("Zoë Müller") == "Zoë Müller"
    for old in (
        "Verify at sankt-ready.evil.ch",
        "Anna ｈｔｔｐｓ",
        "Anna ꓽᐟᐟ",
        "Anna͏",
        "<b>A</b> B",
    ):
        assert visible_name(old) == "your partner"


def test_fr11_fr36_the_mails_with_a_calendar_entry_are_wrapped_like_the_booking_mail(
    monkeypatch,
):
    """Review of #47 by CS 1: the hint on the calendar invitation made lines of 110 and 142
    characters in the setup mail, and the independent review found the same in the mails when
    invitations are turned on or off. They are wrapped at 72 like booked_mail, also with a long
    double name. Wrapping changes only line breaks inside a paragraph: the same words, the same
    paragraphs, and the link on its own line, which the mail to the partner always has."""
    start = datetime(2026, 12, 10, 9, tzinfo=UTC)
    link = "https://sanktready.ch/sessions/12"
    cal = CalendarPart("REQUEST", "x")

    def mails(name: str) -> list:
        made = [
            calendar_entry_mail("a@b.ch", name, start, cal),
            calendar_entry_removed_mail("a@b.ch", name, start, CalendarPart("CANCEL", "x")),
        ]
        for options in product((cal, None), (True, False), (False, True), (False, True)):
            calendar, by_me, first, draft = options
            for agree_by in (None, start - timedelta(days=1)):
                made.append(
                    setup_changed_mail(
                        "a@b.ch",
                        name,
                        start,
                        link,
                        by_me,
                        calendar,
                        first=first,
                        draft=draft,
                        agree_by=agree_by,
                    )
                )
        return made

    for name in ("Anna", "Anna-Maria Müller-Lüdenscheidt"):
        wrapped = mails(name)
        with monkeypatch.context() as patch:
            patch.setattr(email, "_wrap", lambda text: text)
            unwrapped = mails(name)
        for mail, before in zip(wrapped, unwrapped, strict=True):
            assert all(len(line) <= 72 for line in mail.text.splitlines()), mail.text
            assert mail.text.split() == before.text.split(), mail.text  # the same words
            assert mail.text.count("\n\n") == before.text.count("\n\n"), mail.text
            assert "Müller-\n" not in mail.text and "Anna-\n" not in mail.text  # review of #33
            assert link not in mail.text or link in mail.text.splitlines(), mail.text
        # setup_changed_mail to the partner (not by_me) always has the link
        partner_mails = [m for m in wrapped[2:] if m.subject != "Your calendar entry was updated"]
        assert len(partner_mails) == 16
        assert all(link in mail.text.splitlines() for mail in partner_mails)

"""#52 (CS 2): deleting one's account. What goes, what stays for the others, and the points that
stay with the address while they count (weekly of 2.12.2026; decisions Lukas 8.12.2026)."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

import app.models as m
from app import repositories
from app.api import profile as api
from app.api.ratings import PARTNER_DELETED
from app.main import app
from app.services import accounts, jobs, rate_limit, rules
from domain.ratings_blacklist import POINTS_EXPIRY, RATING_WINDOW
from tests.api.conftest import PASSWORD, Outbox, sign_up
from tests.api.test_ratings import BEN, GOOD, overview_entry, rate, session
from tests.api.test_ratings import pair as pair  # noqa: F401  (fixture)
from tests.api.test_session_files import upload
from tests.api.test_suspension import book_and_cancel_late, publish

ANNA = "anna.muster@student.unisg.ch"


def delete(client: TestClient, password: str = PASSWORD):
    return client.request("DELETE", "/api/me", json={"password": password})


def count(db: Session, model, *where) -> int:
    return db.scalar(select(func.count()).select_from(model).where(*where))


def test_52_a_wrong_password_deletes_nothing(pair, db: Session):
    anna, _, anna_id, _ = pair
    wrong = delete(anna, "not my password")
    assert (wrong.status_code, wrong.json()["detail"]) == (400, api.WRONG_PASSWORD)
    assert db.get(m.User, anna_id).email == ANNA
    assert anna.get("/api/me").status_code == 200
    for _ in range(4):
        delete(anna, "still wrong")
    blocked = delete(anna)  # five wrong ones: even the right one waits 15 minutes
    assert (blocked.status_code, blocked.json()["detail"]) == (429, api.TOO_MANY)
    rate_limit.delete_account_by_user.reset()
    assert delete(anna, "x" * 129).status_code == 422  # like the login, at most 128


def test_52_the_account_goes_and_the_address_can_sign_up_again(pair, db: Session, outbox: Outbox):
    anna, _, anna_id, _ = pair
    db.add(m.CalendarSettings(student_id=anna_id))
    db.commit()
    free = publish(anna, 72)
    response = delete(anna)
    assert response.status_code == 204, response.text
    assert "sr_session" in response.headers["set-cookie"]  # the cookie goes too

    db.expire_all()
    user = db.get(m.User, anna_id)
    assert (user.email, user.password_hash) == (None, None) and user.deleted_at is not None
    assert db.get(m.Profile, anna_id) is None and db.get(m.CalendarSettings, anna_id) is None
    assert count(db, m.AuthSession, m.AuthSession.user_id == anna_id) == 0
    assert db.get(m.Slot, free).deleted_at is not None  # the free slot is withdrawn
    assert anna.get("/api/me").status_code == 401
    login = TestClient(app).post("/api/auth/login", json={"email": ANNA, "password": PASSWORD})
    assert login.status_code == 401
    assert count(db, m.KeptPoints) == 0  # no point, no session: nothing kept of the address

    again = TestClient(app)
    assert sign_up(again, outbox)["id"] != anna_id  # a new account, without the old history


def test_52_a_coming_session_is_cancelled_with_the_mail(pair, db: Session, outbox: Outbox):
    anna, ben, _, _ = pair
    booking = ben.post("/api/bookings", json={"slot_id": publish(anna, 72)}).json()["id"]
    outbox.mails.clear()
    assert delete(anna).status_code == 204
    db.expire_all()
    cancelled = db.get(m.Booking, booking)
    assert cancelled.status == m.BookingStatus.CANCELLED
    assert cancelled.cancel_reason == m.CancelReason.BY_STUDENT
    assert any(BEN in mail.to for mail in outbox.mails)  # FR-10: Ben learns of it
    assert ben.get("/api/overview").json()["upcoming"] == []


def test_52_a_session_that_keeps_coming_is_409_not_an_erased_account(
    pair, db: Session, monkeypatch
):
    """Review of #73 by CS 1: after five rounds erase ran anyway, and a session booked in the last
    one stayed active with an account without address. The free slots go first now, and a session
    still coming after five rounds is 409 (here: the cancellation never goes through)."""
    anna, ben, anna_id, _ = pair
    free = publish(anna, 96)
    booking = ben.post("/api/bookings", json={"slot_id": publish(anna, 72)}).json()["id"]
    monkeypatch.setattr(api.bookings, "cancel", lambda *args: None)
    refused = delete(anna)
    assert (refused.status_code, refused.json()["detail"]) == (409, api.STILL_BOOKING)
    db.expire_all()
    assert db.get(m.User, anna_id).email == ANNA and db.get(m.Profile, anna_id) is not None
    assert db.get(m.Booking, booking).status == m.BookingStatus.ACTIVE
    assert db.get(m.Slot, free).deleted_at is not None  # withdrawn before the rounds


def test_52_the_partner_keeps_history_and_scores(pair, db: Session):
    """Ben's past session stays, as «Deleted account»; Anna's ratings of Ben still count in his
    scores (FR-15), and Ben's ratings of Anna are gone."""
    anna, ben, anna_id, ben_id = pair
    sessions = [session(db, anna, ben, timedelta(days=d)) for d in (2, 3, 4)]
    for booking in sessions:
        assert rate(anna, booking, **GOOD).status_code == 201
        assert rate(ben, booking, **GOOD).status_code == 201
    before = rules.public_scores(db, {ben_id}, datetime.now(UTC))[ben_id]
    assert before[0] is not None

    assert delete(anna).status_code == 204
    db.expire_all()
    assert rules.public_scores(db, {ben_id}, datetime.now(UTC))[ben_id] == before
    past = ben.get("/api/overview").json()["past"]
    assert [s["id"] for s in past] == sessions  # newest first: 2, 3, 4 days ago
    assert past[0]["partner"]["name"] == accounts.DELETED_NAME
    assert past[0]["partner"]["deleted"] is True and past[0]["partner"]["programme"] == ""
    # the card the name opens (UI review of CS 2) is empty too
    assert not past[0]["partner"].keys() & {"gpa", "linkedin_url"}  # past: no card at all (#75)
    # Ben's ratings of Anna stay as empty rows (FR-14: he rated), without scores or text
    emptied = db.scalars(select(m.Rating).where(m.Rating.rated_id == anna_id)).all()
    assert len(emptied) == 3
    assert all(r.punctuality is None and r.feedback == "" and r.sub_feedback == {} for r in emptied)
    assert count(db, m.Rating, m.Rating.rater_id == anna_id) == 3
    setup = ben.get(f"/api/bookings/{sessions[0]}/setup")  # code review of #52: was a 500
    assert setup.status_code == 200, setup.text
    assert setup.json()["partner_email"] is None


def test_52_only_a_no_show_can_still_be_reported(pair, db: Session):
    """Decision Lukas: within the 7 days a rating of the deleted account is refused, a no-show
    report goes through, and its points stay with the address."""
    anna, ben, anna_id, _ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    assert delete(anna).status_code == 204
    refused = rate(ben, booking, **GOOD)
    assert (refused.status_code, refused.json()["detail"]) == (409, PARTNER_DELETED)
    assert rate(ben, booking, no_show=True).status_code == 201
    assert rules.status_of(db, anna_id, datetime.now(UTC)).points == 2
    assert count(db, m.KeptPoints) == 1  # kept: the session was within the window


def test_52_nothing_left_to_rate_is_no_open_rating(pair, db: Session):
    """Design feedback of Lukas (8.12.2026): the overview asked Ben to rate a session with a
    deleted account that he could neither rate nor report. Open only while a no-show is possible."""
    anna, ben, *_ = pair
    reportable = session(db, anna, ben, timedelta(hours=2))
    no_setup = session(db, anna, ben, timedelta(hours=2), agreed=False)
    assert delete(anna).status_code == 204
    assert overview_entry(ben, reportable)["rating"] == "open"
    gone = overview_entry(ben, no_setup)
    assert (gone["rating"], gone["rate_until"]) == (None, None)
    assert rate(ben, no_setup, no_show=True).status_code == 422  # the route refuses it too


def test_52_a_rating_by_a_deleted_account_stays_hidden_until_the_no_show_or_7_days(
    pair, db: Session
):
    """Review of #73 by CS 1 (FR-16): Anna rates Ben badly and deletes. Revealed at once, Ben
    could read it and then report her as a no-show, knowing the rating. It stays hidden until his
    report (the answer that is still possible) or the end of the 7 days, as for every rating."""
    anna, ben, _, ben_id = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    bad = {**GOOD, "punctuality": 1, "feedback": "Came unprepared."}
    assert rate(anna, booking, **bad).status_code == 201
    assert delete(anna).status_code == 204
    assert overview_entry(ben, booking)["received"] is None
    later = datetime.now(UTC) + RATING_WINDOW + timedelta(hours=1)
    assert repositories.ratings_received(db, {ben_id}, datetime.now(UTC))[ben_id] == []
    assert len(repositories.ratings_received(db, {ben_id}, later)[ben_id]) == 1

    assert rate(ben, booking, no_show=True).status_code == 201  # his answer: now it shows
    assert overview_entry(ben, booking)["received"]["feedback"] == "Came unprepared."


def test_52_no_no_show_after_a_rating(pair, db: Session):
    """Code review of #52: Ben rated the session, Anna deletes; his rating stays as an empty row,
    so he cannot report her as a no-show on top (FR-14)."""
    anna, ben, _, _ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    assert rate(ben, booking, **GOOD).status_code == 201
    assert delete(anna).status_code == 204
    assert rate(ben, booking, no_show=True).status_code == 409


def test_52_a_no_show_report_against_the_account_stays_without_text(pair, db: Session):
    """It decides with option D whether a mutual report frees a point, also Ben's."""
    anna, ben, anna_id, _ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    assert rate(ben, booking, no_show=True).status_code == 201
    assert delete(anna).status_code == 204
    db.expire_all()
    [kept] = db.scalars(select(m.Rating).where(m.Rating.rated_id == anna_id)).all()
    assert kept.no_show and kept.feedback == "" and kept.sub_feedback == {}


def test_52_points_come_back_with_the_address_and_go_after_they_expire(
    pair, db: Session, outbox: Outbox
):
    """A late cancellation by the deletion itself: 1 point (FR-10), kept as an HMAC of the address.
    Signing up again in time brings it back. The tick forgets the address once it expired and no
    account of it lives (decision Lukas 8.12.2026, after the review of #73 by CS 1)."""
    anna, ben, anna_id, _ = pair
    ben.post("/api/bookings", json={"slot_id": publish(anna, 3)})  # in 3 hours: a late cancel
    assert delete(anna).status_code == 204
    [kept] = db.scalars(select(m.KeptPoints)).all()
    assert kept.user_id == anna_id and kept.email_key == accounts.email_key(ANNA)
    assert ANNA not in kept.email_key  # an HMAC, not the address

    again = TestClient(app)
    new_id = sign_up(again, outbox)["id"]
    assert again.get("/api/blacklist").json()["points"] == 1
    assert rules.status_of(db, anna_id, datetime.now(UTC)).points == 0

    later = datetime.now(UTC) + POINTS_EXPIRY + RATING_WINDOW
    assert accounts.drop_kept(db, later) == {"kept_points": 0}  # the new account lives
    assert delete(again).status_code == 204
    assert accounts.drop_kept(db, later) == {"kept_points": 1}  # the address, both rows
    assert db.scalar(select(m.KeptPoints)) is None
    assert new_id != anna_id


def test_52_a_suspension_comes_back_too(pair, db: Session, outbox: Outbox):
    """Ben has 4 points and is suspended (FR-28). He deletes and signs up again: still suspended."""
    anna, ben, _, ben_id = pair
    for hours in (3, 5, 7, 9):
        book_and_cancel_late(anna, ben, hours)
    assert ben_id in rules.suspended_students(db, datetime.now(UTC))
    assert delete(ben).status_code == 204

    # the tick does not tell a deleted account when its suspension ends (it has no address)
    later = datetime.now(UTC) + timedelta(days=200)
    assert jobs.suspension_lifted(db, later, Outbox()) == {"suspension_lifted_mails": 0}

    again = TestClient(app)
    new_id = sign_up(again, outbox, BEN, name="Ben Beispiel")["id"]
    assert new_id in rules.suspended_students(db, datetime.now(UTC))
    with pytest.raises(AssertionError, match="403"):  # FR-29: a suspended student cannot publish
        publish(again, 30)


def test_52_a_no_show_reported_after_signing_up_again_goes_to_the_new_account(
    pair, db: Session, outbox: Outbox
):
    anna, ben, anna_id, _ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    assert delete(anna).status_code == 204
    new_id = sign_up(TestClient(app), outbox)["id"]
    assert rate(ben, booking, no_show=True).status_code == 201
    assert rules.status_of(db, new_id, datetime.now(UTC)).points == 2
    assert rules.status_of(db, anna_id, datetime.now(UTC)).points == 0


def test_52_signed_up_again_the_blacklist_names_the_partner_not_the_old_account(
    pair, db: Session, outbox: Outbox
):
    """Review of #73 by CS 1: Anna has the slot, Ben books, Anna cancels late (1 point), deletes
    and signs up again. Her blacklist names Ben, not «a deleted account» (her own old one); and a
    no-show Ben can still report against the old account makes her standing provisional. The
    tick keeps the old account's row while the new one lives, so this holds after 7 days too."""
    anna, ben, _, _ = pair
    late = ben.post("/api/bookings", json={"slot_id": publish(anna, 3)}).json()["id"]
    assert anna.post(f"/api/bookings/{late}/cancel").json() == {"points": 1}
    session(db, anna, ben, timedelta(hours=2))  # Ben may report her as a no-show for 7 days
    assert delete(anna).status_code == 204

    again = TestClient(app)
    sign_up(again, outbox)
    got = again.get("/api/blacklist").json()
    assert [p["partner"] for p in got["history"]] == ["Ben Beispiel"]
    assert got["provisional_until"] is not None
    later = datetime.now(UTC) + RATING_WINDOW + timedelta(days=1)
    assert accounts.drop_kept(db, later) == {"kept_points": 0}
    assert again.get("/api/blacklist").json()["history"][0]["partner"] == "Ben Beispiel"


def test_52_signed_up_again_provisional_only_while_a_no_show_can_come(
    pair, db: Session, outbox: Outbox
):
    """Code review of #73: the old account's sessions make the standing provisional only while
    Ben can still report it. Not once Ben rated (each rates once, FR-14: the old account never
    rates again, so «not both rated» never ended), nor when it joined the call in time (A12,
    asked of the old account, not of the new one)."""
    anna, ben, anna_id, _ = pair
    rated = session(db, anna, ben, timedelta(hours=2))
    assert rate(ben, rated, **GOOD).status_code == 201
    joined = session(db, anna, ben, timedelta(hours=3))
    start = db.get(m.Slot, db.get(m.Booking, joined).slot_id).start
    db.add(m.CallJoin(booking_id=joined, student_id=anna_id, joined_at=start))
    db.commit()
    assert delete(anna).status_code == 204

    again = TestClient(app)
    sign_up(again, outbox)
    assert again.get("/api/blacklist").json()["provisional_until"] is None


def test_52_a_deleted_partner_leaves_no_provisional_standing(pair, db: Session):
    """Code review of #73: Ben deletes without rating; he can report nothing any more, so Anna's
    standing is not provisional for the 7 days."""
    anna, ben, _, _ = pair
    session(db, anna, ben, timedelta(hours=2))
    assert anna.get("/api/blacklist").json()["provisional_until"] is not None
    assert delete(ben).status_code == 204
    assert anna.get("/api/blacklist").json()["provisional_until"] is None


def test_52_the_tick_keeps_the_address_while_a_no_show_can_come(pair, db: Session):
    anna, ben, _, _ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    slot = db.get(m.Slot, db.get(m.Booking, booking).slot_id)
    end = slot.start + timedelta(minutes=slot.duration_minutes)
    assert delete(anna).status_code == 204
    # the boundary included, like validate_rating: at end + RATING_WINDOW a no-show still comes
    assert accounts.drop_kept(db, end + RATING_WINDOW) == {"kept_points": 0}
    assert accounts.drop_kept(db, end + RATING_WINDOW + timedelta(minutes=1)) == {"kept_points": 1}


def test_52_signing_up_and_deleting_in_between_loses_no_point(pair, db: Session, outbox: Outbox):
    """Security review of #52: Anna deletes A after a session, signs up (B) and deletes B at once,
    then Ben reports the no-show (it goes to B). Signing up a third time (C) brings it back."""
    anna, ben, anna_id, _ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    assert delete(anna).status_code == 204
    second = TestClient(app)
    second_id = sign_up(second, outbox)["id"]
    assert delete(second).status_code == 204  # no point, no session: still kept (A's follows)
    assert rate(ben, booking, no_show=True).status_code == 201
    assert rules.status_of(db, second_id, datetime.now(UTC)).points == 2

    third = TestClient(app)
    third_id = sign_up(third, outbox)["id"]
    assert rules.status_of(db, third_id, datetime.now(UTC)).points == 2
    assert third.get("/api/blacklist").json()["points"] == 2
    for old in (anna_id, second_id):
        assert rules.status_of(db, old, datetime.now(UTC)).points == 0


def test_52_deleting_the_address_a_second_time_works(pair, db: Session, outbox: Outbox):
    """Security review of #52: with one row per address, the second deletion while the first row
    was kept failed with 500, after the sessions were already cancelled."""
    anna, ben, _, ben_id = pair
    for hours in (3, 5, 7, 9):
        book_and_cancel_late(anna, ben, hours)
    assert delete(ben).status_code == 204
    again = TestClient(app)
    sign_up(again, outbox, BEN, name="Ben Beispiel")
    assert delete(again).status_code == 204, delete(again).text
    assert count(db, m.KeptPoints, m.KeptPoints.email_key == accounts.email_key(BEN)) == 2

    third = TestClient(app)
    new_id = sign_up(third, outbox, BEN, name="Ben Beispiel")["id"]
    assert new_id in rules.suspended_students(db, datetime.now(UTC))  # still suspended
    later = datetime.now(UTC) + POINTS_EXPIRY + timedelta(days=200)
    assert accounts.drop_kept(db, later) == {"kept_points": 0}  # the third account lives
    assert delete(third).status_code == 204
    assert accounts.drop_kept(db, later) == {"kept_points": 1}  # the address, all three rows
    assert count(db, m.KeptPoints) == 0 and ben_id != new_id


def test_52_the_address_without_its_plus_tag():
    """The HSG mail delivers first.last+x@ to first.last@: the points know both."""
    assert accounts.email_key("Ben.Beispiel+x@student.unisg.ch ") == accounts.email_key(BEN)


def test_52_the_pdfs_of_the_account_go_at_once(pair, db: Session):
    """#55 (decision Lukas 8.12.2026): the files the account added go with it, also those of a
    running session (not cancelled by the deletion); the partner's files stay for the partner."""
    anna, ben, _, ben_id = pair
    booking = session(db, anna, ben, timedelta(minutes=10))
    for client in (anna, ben):
        assert upload(client, booking).status_code == 201
    assert delete(anna).status_code == 204
    left = db.scalars(select(m.SessionFile)).all()
    assert [f.uploader_id for f in left] == [ben_id]

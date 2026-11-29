"""Own calendar feed per student (CS 1): a secret link that calendar programs subscribe to, without
login. Invitations by mail may be turned off while the feed is on, so no session shows twice.
"""

from datetime import timedelta
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient
from icalendar import Calendar

from app.main import app
from tests.api.conftest import Outbox
from tests.api.test_calendar_invitations import ANNA, BEN, booked  # noqa: F401  (fixture)


def path(url: str) -> str:
    return urlsplit(url).path


@pytest.fixture
def stranger(client: TestClient) -> TestClient:
    """A calendar program: no login cookie (``client`` sets up the test database)."""
    return TestClient(app)


def test_defaults_without_a_feed(client: TestClient, outbox: Outbox):
    from tests.api.conftest import sign_up

    sign_up(client, outbox)
    state = client.get("/api/calendar").json()
    assert (state["feed"], state["invitations"], state["feed_url"]) == (False, True, None)
    assert (state["connected"], state["windows"]) == (False, [])


def test_the_feed_shows_the_students_sessions_without_login(booked, stranger: TestClient):  # noqa: F811
    anna, ben, booking_id, start = booked
    created = ben.post("/api/calendar/feed").json()
    assert created["feed"] is True
    url = created["feed_url"]
    assert url.startswith("http://localhost:5173/api/feed/") and url.endswith(".ics")
    assert ben.get("/api/calendar").json()["feed_url"] is None  # shown only once

    response = stranger.get(path(url))
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/calendar")
    calendar = Calendar.from_ical(response.text)
    assert calendar["method"] == "PUBLISH"
    [event] = calendar.walk("VEVENT")
    assert event["uid"] == f"booking-{booking_id}@localhost"  # same UID as the invitations
    assert event["summary"] == "Mock interview with Anna Muster (Technical)"
    assert event.decoded("dtstart") == start
    assert "attendee" not in event  # a feed names nobody
    [alarm] = event.walk("VALARM")  # reminder 30 minutes before (idea of CS 2, PR #14)
    assert alarm.decoded("trigger") == -timedelta(minutes=30)


def test_a_new_link_replaces_the_old_one(booked, stranger: TestClient):  # noqa: F811
    _, ben, _, _ = booked
    old = ben.post("/api/calendar/feed").json()["feed_url"]
    new = ben.post("/api/calendar/feed").json()["feed_url"]
    assert stranger.get(path(old)).status_code == 404
    assert stranger.get(path(new)).status_code == 200
    ben.delete("/api/calendar/feed")
    assert stranger.get(path(new)).status_code == 404


def test_a_cancelled_session_leaves_the_feed(booked, stranger: TestClient):  # noqa: F811
    _, ben, booking_id, _ = booked
    url = ben.post("/api/calendar/feed").json()["feed_url"]
    ben.post(f"/api/bookings/{booking_id}/cancel")
    assert Calendar.from_ical(stranger.get(path(url)).text).walk("VEVENT") == []


def test_guessed_or_malformed_links_find_nothing(stranger: TestClient):
    assert stranger.get("/api/feed/" + "a" * 43 + ".ics").status_code == 404
    assert stranger.get("/api/feed/x.ics").status_code == 422


def test_invitations_can_be_turned_off_only_with_a_feed(booked, outbox: Outbox):  # noqa: F811
    anna, ben, booking_id, _ = booked
    off = {"invitations": False}
    assert ben.put("/api/calendar/invitations", json=off).status_code == 409
    ben.post("/api/calendar/feed")
    assert ben.put("/api/calendar/invitations", json=off).json()["invitations"] is False

    outbox.mails.clear()
    anna.put(
        f"/api/bookings/{booking_id}/setup",
        json={"online": True, "location": "https://meet.example.com/x"},
    )
    [to_anna, to_ben] = outbox.mails  # Ben is still told, but without calendar part
    assert to_anna.calendar is not None
    assert to_ben.to == BEN and to_ben.calendar is None

    outbox.mails.clear()
    ben.put(
        f"/api/bookings/{booking_id}/setup",
        json={"online": True, "location": "https://meet.example.com/y"},
    )
    assert [mail.to for mail in outbox.mails] == [ANNA]  # no calendar-only mail to Ben

    ben.delete("/api/calendar/feed")  # without the feed the invitations come again
    assert ben.get("/api/calendar").json()["invitations"] is True

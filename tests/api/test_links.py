"""Short links with a count per day (app/api/links.py, wish CS 1, 10.12.2026): /s/screen is the
QR code on the HSG info screens. Only the number is stored, nothing about the person."""

from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from app.api import links
from app.models import LinkVisit


def visits(db) -> dict[tuple[str, date], int]:
    db.expire_all()
    return {(v.source, v.day): v.n for v in db.scalars(select(LinkVisit))}


def at(monkeypatch, moment: datetime) -> None:
    monkeypatch.setattr(links, "utcnow", lambda: moment)


def test_the_screen_link_counts_and_goes_on_to_the_start_page(client, db, monkeypatch):
    at(monkeypatch, datetime(2026, 12, 11, 9, 0, tzinfo=UTC))
    for _ in range(3):
        response = client.get("/s/screen", follow_redirects=False)
        assert response.status_code == 302
        assert response.headers["location"] == "/"
        assert response.headers["cache-control"] == "no-store"  # a second scan asks again
        assert "set-cookie" not in response.headers  # nothing to recognise the person by
    assert visits(db) == {("screen", date(2026, 12, 11)): 3}


def test_one_row_per_day_in_st_gallen(client, db, monkeypatch):
    """23:30 UTC on 11.12. is already 12.12. in St. Gallen."""
    at(monkeypatch, datetime(2026, 12, 11, 22, 59, tzinfo=UTC))
    client.get("/s/screen", follow_redirects=False)
    at(monkeypatch, datetime(2026, 12, 11, 23, 30, tzinfo=UTC))
    client.get("/s/screen", follow_redirects=False)
    client.get("/s/screen", follow_redirects=False)
    assert visits(db) == {("screen", date(2026, 12, 11)): 1, ("screen", date(2026, 12, 12)): 2}


def test_unknown_sources_and_head_requests_are_not_counted(client, db):
    """Other names do not fill the table; link scanners check with HEAD and are no visitors."""
    for response in (
        client.get("/s/elsewhere", follow_redirects=False),
        client.head("/s/screen", follow_redirects=False),
    ):
        assert response.status_code == 302
        assert response.headers["location"] == "/"
    assert visits(db) == {}


def test_the_visitor_gets_to_the_page_even_if_counting_fails(client, db, monkeypatch):
    def broken(db, source):
        raise OperationalError("INSERT", {}, Exception("database is down"))

    monkeypatch.setattr(links, "_count", broken)
    response = client.get("/s/screen", follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["location"] == "/"


def test_the_link_needs_no_login_and_ends_on_the_start_page(client):
    """Followed all the way, like a phone after the scan, without any login."""
    response = client.get("/s/screen")
    assert response.history[0].status_code == 302
    assert response.url.path == "/"

"""#55 (CS 2): PDFs for the preparation of a session. Only the two students of an active booking
reach them (404 for everyone else); up to 3 per student and session, 5 MB each, 20 uploads a day
and 50 MB per student, 2 GB in all; uploads until the session is over; deleted 7 days after it, at
once with a cancellation."""

import hashlib
from datetime import UTC, datetime, timedelta
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

import app.models as m
from app.api import session_files as api
from app.main import app
from app.services import rate_limit
from app.services import session_files as rules
from tests.api.conftest import Outbox, sign_up
from tests.api.test_ratings import CARLA, session
from tests.api.test_ratings import pair as pair  # noqa: F401  (fixture)
from tests.api.test_session_changes import accept, propose
from tests.api.test_suspension import publish

PDF = b"%PDF-1.7\n1 0 obj << >> endobj\ntrailer << >>\n%%EOF\n"


def upcoming(anna: TestClient, ben: TestClient, hours: int = 72) -> int:
    """Ben books a slot of Anna in three days, or ``hours`` from now."""
    return ben.post("/api/bookings", json={"slot_id": publish(anna, hours)}).json()["id"]


def upload(client: TestClient, booking_id: int, content: bytes = PDF, name: str = "case.pdf"):
    return client.post(
        f"/api/bookings/{booking_id}/files",
        content=content,
        headers={"Content-Type": "application/pdf", "X-File-Name": quote(name)},
    )


def files(client: TestClient, booking_id: int):
    return client.get(f"/api/bookings/{booking_id}/files")


def stored(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(m.SessionFile))


def test_55_both_students_see_and_download_the_files(pair, db: Session):
    anna, ben, *_ = pair
    booking = upcoming(anna, ben)
    response = upload(ben, booking, name="Market sizing.pdf")
    assert response.status_code == 201, response.text
    [file] = response.json()["files"]
    assert (file["name"], file["size"], file["mine"]) == ("Market sizing.pdf", len(PDF), True)

    seen = files(anna, booking).json()
    assert seen["uploads_open"] is True and seen["max_files"] == 3
    assert [(f["name"], f["mine"]) for f in seen["files"]] == [("Market sizing.pdf", False)]

    download = anna.get(f"/api/bookings/{booking}/files/{file['id']}")
    assert download.status_code == 200 and download.content == PDF
    assert download.headers["content-type"] == "application/pdf"
    assert download.headers["content-disposition"].startswith("attachment;")
    assert "filename*=UTF-8''Market%20sizing.pdf" in download.headers["content-disposition"]
    assert download.headers["x-content-type-options"] == "nosniff"
    assert download.headers["content-security-policy"] == "sandbox"
    assert "no-store" in download.headers["cache-control"]
    # the preview in the page reads these bytes with fetch (pdf.js), it never frames the route
    assert download.headers["x-frame-options"] == "DENY"
    row = db.scalar(select(m.SessionFile))
    assert row.sha256 == hashlib.sha256(PDF).hexdigest()


def test_55_nobody_else_reaches_the_files(pair, outbox: Outbox):
    anna, ben, *_ = pair
    booking = upcoming(anna, ben)
    file_id = upload(ben, booking).json()["files"][0]["id"]
    carla = TestClient(app)
    sign_up(carla, outbox, CARLA, name="Carla Muster")
    url = f"/api/bookings/{booking}/files"
    assert files(carla, booking).status_code == 404
    assert upload(carla, booking).status_code == 404
    assert carla.get(f"{url}/{file_id}").status_code == 404
    assert carla.delete(f"{url}/{file_id}").status_code == 404
    assert TestClient(app).get(f"{url}/{file_id}").status_code == 401
    # a file of another session through one's own booking: 404 as well
    other = upcoming(anna, carla, 96)
    assert carla.get(f"/api/bookings/{other}/files/{file_id}").status_code == 404


def test_55_only_pdfs_up_to_5_mb_and_three_each_per_session(pair):
    """Three places each (review of PR #71 by CS 1): Ben's three leave Anna hers."""
    anna, ben, *_ = pair
    booking = upcoming(anna, ben)
    html = upload(ben, booking, b"<html><script>alert(1)</script></html>", name="cv.pdf")
    assert (html.status_code, html.json()["detail"]) == (415, api.NOT_PDF)
    big = upload(ben, booking, PDF + b"0" * rules.MAX_BYTES)
    assert (big.status_code, big.json()["detail"]) == (413, api.TOO_LARGE)
    late_header = upload(ben, booking, b" " * 1000 + PDF)  # readers accept it within 1024 bytes
    assert late_header.status_code == 201
    assert upload(ben, booking).status_code == 201
    assert upload(ben, booking).status_code == 201
    fourth = upload(ben, booking)
    assert (fourth.status_code, fourth.json()["detail"]) == (409, api.FULL)
    for _ in range(rules.MAX_FILES):
        assert upload(anna, booking).status_code == 201
    assert upload(anna, booking).json()["detail"] == api.FULL


def test_55_at_most_50_mb_per_student_over_all_sessions(pair, monkeypatch):
    """Review of PR #71 by CS 1: without it, a few accounts with sessions booked 90 days ahead
    fill the 2 GB for everyone."""
    anna, ben, *_ = pair
    first, second = upcoming(anna, ben), upcoming(anna, ben, 96)
    monkeypatch.setattr(rules, "BYTES_PER_STUDENT", len(PDF) * 2)
    assert upload(ben, first).status_code == 201
    assert upload(ben, second).status_code == 201
    full = upload(ben, first)
    assert (full.status_code, full.json()["detail"]) == (409, api.MINE_FULL)
    assert upload(anna, first).status_code == 201  # Anna has her own


def test_55_the_name_is_not_in_the_address(pair):
    """Review of PR #71 by CS 1: uvicorn logs the path with the query (to the logs of Azure), so
    the name, often the student's own, comes URL-encoded in a header."""
    anna, ben, *_ = pair
    booking = upcoming(anna, ben)
    response = upload(ben, booking, name="CV Anna Müster.pdf")
    assert response.json()["files"][0]["name"] == "CV Anna Müster.pdf"
    assert str(response.request.url).endswith(f"/api/bookings/{booking}/files")
    # a long name in Chinese is 9 encoded characters each: cut to 100, not refused
    long = upload(ben, booking, name="漢" * 500 + ".pdf")
    assert long.status_code == 201, long.text
    assert long.json()["files"][-1]["name"] == "漢" * (rules.NAME_LENGTH - 4) + ".pdf"


def test_55_twenty_uploads_a_day_per_student(pair):
    anna, ben, *_ = pair
    booking = upcoming(anna, ben)
    for _ in range(rules.UPLOADS_PER_DAY):  # also refused ones count: no 5 MB without end
        assert upload(ben, booking, b"not a pdf").status_code == 415
    refused = upload(ben, booking)
    assert (refused.status_code, refused.json()["detail"]) == (429, api.TOO_MANY)
    assert upload(anna, booking).status_code == 201  # Anna has her own


def test_55_a_clear_message_when_all_files_together_are_too_big(pair, monkeypatch):
    anna, ben, *_ = pair
    booking = upcoming(anna, ben)
    monkeypatch.setattr(rules, "TOTAL_BYTES", len(PDF) * 2)
    assert upload(ben, booking).status_code == 201
    assert upload(ben, booking).status_code == 201
    full = upload(anna, booking)
    assert (full.status_code, full.json()["detail"]) == (507, api.NO_SPACE)


def test_55_the_name_is_cleaned_and_never_decides_the_type():
    assert rules.clean_name("../../etc/passwd") == "passwd.pdf"
    assert rules.clean_name("C:\\Users\\anna\\CV 2026.PDF") == "CV 2026.pdf"
    assert rules.clean_name("cv\u202efdp.exe") == "cvfdp.exe.pdf"  # no right-to-left mark
    assert rules.clean_name("a\r\nSet-Cookie: x.pdf") == "aSet-Cookie: x.pdf"  # no header line
    assert rules.clean_name("") == rules.clean_name(None) == "file.pdf"
    assert rules.clean_name(" ... ") == "file.pdf"
    long = rules.clean_name("x" * 300 + ".pdf")
    assert len(long) == rules.NAME_LENGTH and long.endswith(".pdf")


def test_55_a_name_with_quotes_or_umlauts_still_downloads(pair):
    anna, ben, *_ = pair
    booking = upcoming(anna, ben)
    file_id = upload(ben, booking, name='Lösung "final".pdf').json()["files"][0]["id"]
    header = anna.get(f"/api/bookings/{booking}/files/{file_id}").headers["content-disposition"]
    assert "filename=\"L?sung 'final'.pdf\"" not in header  # no ? in the fallback
    assert "filename*=UTF-8''L%C3%B6sung%20%22final%22.pdf" in header


def test_55_one_deletes_only_ones_own_files(pair):
    anna, ben, *_ = pair
    booking = upcoming(anna, ben)
    file_id = upload(ben, booking).json()["files"][0]["id"]
    url = f"/api/bookings/{booking}/files/{file_id}"
    refused = anna.delete(url)
    assert (refused.status_code, refused.json()["detail"]) == (403, api.NOT_YOURS)
    assert ben.delete(url).json()["files"] == []
    assert anna.get(url).status_code == 404


def test_55_uploads_until_the_session_is_over_downloads_after(pair, db: Session):
    anna, ben, *_ = pair
    running = session(db, anna, ben, timedelta(minutes=30))  # 60 minutes, started 30 ago
    file_id = upload(ben, running).json()["files"][0]["id"]
    booking = db.get(m.Booking, running)
    booking.ended_at = datetime.now(UTC)  # #54: ended early, also for the files
    db.commit()
    assert files(anna, running).json()["uploads_open"] is False
    closed = upload(anna, running)
    assert (closed.status_code, closed.json()["detail"]) == (409, api.CLOSED)
    assert anna.get(f"/api/bookings/{running}/files/{file_id}").status_code == 200

    over = session(db, anna, ben, timedelta(hours=2))
    assert upload(ben, over).status_code == 409


def test_55_a_cancellation_deletes_the_files_at_once(pair, db: Session):
    anna, ben, *_ = pair
    cancelled = upcoming(anna, ben)
    upload(ben, cancelled)
    agreed = upcoming(anna, ben, 96)
    upload(anna, agreed)
    assert stored(db) == 2

    assert ben.post(f"/api/bookings/{cancelled}/cancel").status_code == 200
    assert stored(db) == 1
    proposal = propose(anna, agreed, kind="cancel").json()["proposal"]
    assert accept(ben, agreed, proposal).status_code == 200  # #54: both agreed to cancel
    assert stored(db) == 0
    assert files(anna, cancelled).status_code == 404


def test_55_the_tick_deletes_files_7_days_after_the_session(pair, db: Session):
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(minutes=30))
    file_id = upload(ben, booking).json()["files"][0]["id"]
    slot = db.get(m.Slot, db.get(m.Booking, booking).slot_id)
    end = slot.start + timedelta(minutes=slot.duration_minutes)

    assert rules.delete_old(db, end + rules.KEEP - timedelta(minutes=1)) == {"session_files": 0}
    assert anna.get(f"/api/bookings/{booking}/files/{file_id}").status_code == 200
    assert rules.delete_old(db, end + rules.KEEP) == {"session_files": 1}
    assert stored(db) == 0
    # the preview and the download of a page left open answer 404, not the old bytes
    assert anna.get(f"/api/bookings/{booking}/files/{file_id}").status_code == 404


def test_55_the_tick_also_takes_files_a_cancellation_left(pair, db: Session):
    """A safety net: every cancellation deletes them itself (drop); a booking cancelled some other
    way, e.g. by hand in the database, loses them with the next tick."""
    anna, ben, *_ = pair
    booking = upcoming(anna, ben)
    upload(ben, booking)
    db.get(m.Booking, booking).status = m.BookingStatus.CANCELLED
    db.commit()
    assert rules.delete_old(db, datetime.now(UTC)) == {"session_files": 1}


def test_55_the_overview_counts_the_partners_files(pair):
    anna, ben, *_ = pair
    booking = upcoming(anna, ben)
    upload(ben, booking)
    upload(ben, booking)
    upload(anna, booking)

    def count(client: TestClient) -> int:
        [entry] = [b for b in client.get("/api/overview").json()["upcoming"] if b["id"] == booking]
        return entry["partner_files"]

    assert (count(anna), count(ben)) == (2, 1)


@pytest.fixture(autouse=True)
def _fresh_limit():
    rate_limit.session_files_by_student.reset()

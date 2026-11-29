"""Package G, step 7 (CS 2): the mail when a suspension ends (FR-27), jobs.suspension_lifted."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

import app.models as m
from app.config import get_settings
from app.main import app
from app.services import jobs
from tests.api.conftest import Outbox, sign_up
from tests.api.test_ratings import BEN, rate, session
from tests.api.test_suspension import book_and_cancel_late, move_points_back

LIFTED = "Your suspension has ended"


@pytest.fixture
def pair(client: TestClient, outbox: Outbox):
    sign_up(client, outbox)
    ben = TestClient(app)
    sign_up(ben, outbox, BEN, name="Ben Beispiel")
    return client, ben


def lifted_mails(outbox: Outbox) -> list:
    return [mail for mail in outbox.mails if mail.subject == LIFTED]


def suspend_ben(anna: TestClient, ben: TestClient, first_hour: int = 3) -> None:
    for hours in range(first_hour, first_hour + 8, 2):  # four late cancellations: 4 points
        book_and_cancel_late(anna, ben, hours)


def tick(db: Session, outbox: Outbox) -> dict[str, int]:
    return jobs.suspension_lifted(db, datetime.now(UTC), outbox)


def test_fr27_one_mail_when_the_suspension_ends(pair, db: Session, outbox: Outbox):
    anna, ben = pair
    suspend_ben(anna, ben)
    assert tick(db, outbox) == {"suspension_lifted_mails": 0}  # suspended: noted, no mail
    assert db.scalar(select(m.SuspensionNotice.student_id)) is not None

    move_points_back(db, timedelta(days=121))  # the 120 days are over
    assert tick(db, outbox) == {"suspension_lifted_mails": 1}
    (mail,) = lifted_mails(outbox)
    assert mail.to == BEN
    assert f"{get_settings().app_base_url.rstrip('/')}/blacklist" in mail.text
    assert "from 0" not in mail.text  # not true when a late report ended it early

    assert tick(db, outbox) == {"suspension_lifted_mails": 0}  # only once
    assert len(lifted_mails(outbox)) == 1


def test_fr27_no_mail_for_someone_never_suspended(pair, db: Session, outbox: Outbox):
    anna, ben = pair
    book_and_cancel_late(anna, ben, 3)
    tick(db, outbox)
    move_points_back(db, timedelta(days=121))
    assert tick(db, outbox) == {"suspension_lifted_mails": 0}
    assert db.scalar(select(m.SuspensionNotice)) is None


def test_fr27_a_second_suspension_gets_its_own_mail(pair, db: Session, outbox: Outbox):
    anna, ben = pair
    suspend_ben(anna, ben)
    tick(db, outbox)
    move_points_back(db, timedelta(days=121))
    tick(db, outbox)

    suspend_ben(anna, ben, first_hour=11)  # suspended again
    tick(db, outbox)
    notice = db.scalar(select(m.SuspensionNotice))
    db.refresh(notice)
    assert notice.lifted_mail_at is None
    move_points_back(db, timedelta(days=121))
    tick(db, outbox)
    assert len(lifted_mails(outbox)) == 2


def test_fr26_a_suspension_lifted_by_a_mutual_no_show_is_told(pair, db: Session, outbox: Outbox):
    """Ben: 2 late cancellations and a no-show reported by Anna = 4 points, suspended. Ben
    reports Anna as well within the 7 days: the first mutual no-show is free (option D)."""
    anna, ben = pair
    book_and_cancel_late(anna, ben, 5)
    book_and_cancel_late(anna, ben, 7)
    booking = session(db, anna, ben, timedelta(hours=2))
    assert rate(anna, booking, no_show=True).status_code == 201
    tick(db, outbox)
    assert lifted_mails(outbox) == []

    assert rate(ben, booking, no_show=True).status_code == 201
    assert tick(db, outbox) == {"suspension_lifted_mails": 1}


def test_fr27_a_failed_mail_is_logged_and_not_sent_again(pair, db: Session, outbox: Outbox):
    anna, ben = pair
    suspend_ben(anna, ben)
    tick(db, outbox)
    move_points_back(db, timedelta(days=121))

    class Broken:
        def send(self, mail):
            raise OSError("relay down")

    sent = jobs.suspension_lifted(db, datetime.now(UTC), Broken())
    assert sent == {"suspension_lifted_mails": 0}  # counted only when sent
    assert tick(db, outbox) == {"suspension_lifted_mails": 0}


def test_fr27_runs_in_the_tick(client: TestClient):
    secret = get_settings().tick_secret
    counts = client.post("/internal/tick", headers={"X-Tick-Secret": secret}).json()
    assert counts["suspension_lifted_mails"] == 0

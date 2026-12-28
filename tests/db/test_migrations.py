"""The migrations form one line (review of PR #23 by CS 2).

Two branches that each add a migration on top of the same revision leave two heads once both are
merged, and `alembic upgrade head` then stops the CI and the start of the container with
"Multiple head revisions". This test fails first, with the two revisions in its message: the
branch merged later sets its `down_revision` to the head of the other one.
"""

import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, create_engine, make_url, text
from sqlalchemy.exc import IntegrityError

from app.config import get_settings
from domain import semester as hsg
from domain.programmes import HSG_LABELS, level_of
from domain.types import Track
from domain.zones import ZURICH

ROOT = Path(__file__).resolve().parents[2]
POSTGRES_URL = os.environ.get("TEST_DATABASE_URL")


def test_the_migrations_have_exactly_one_head():
    script = ScriptDirectory.from_config(Config(str(ROOT / "alembic.ini")))
    heads = script.get_heads()
    assert len(heads) == 1, f"Several migration heads, chain them: {heads}"


@pytest.mark.skipif(not POSTGRES_URL, reason="needs TEST_DATABASE_URL (Postgres)")
def test_35_the_migration_pays_ahead_for_bookings_reminded_before_it(monkeypatch):
    """Fourth review of PR #35 by CS 2: no test found a change to this payment. Bookings reminded
    before b3e8d1f4a6c2 paid for their reminders only; the migration pays their two cancellations
    ahead, for the hour of the deadline, on mails and session_mails. From 7a1c4e9b2f30 up."""
    with own_schema(monkeypatch) as (config, in_schema):
        command.upgrade(config, "7a1c4e9b2f30")
        start = (datetime.now(UTC) + timedelta(days=2)).replace(minute=30, second=0, microsecond=0)
        with in_schema.begin() as db:
            anna, ben = db.scalars(
                text(
                    "INSERT INTO users (email, password_hash) VALUES "
                    "('anna@student.unisg.ch', 'x'), ('ben@student.unisg.ch', 'x') RETURNING id"
                )
            ).all()
            for hours, status, reminded in (
                (0, "active", True),  # paid ahead
                (5, "active", False),  # not reminded: nothing to pay
                (10, "cancelled", True),  # cancelled: nothing will go
                (-72, "active", True),  # started: nothing will go
            ):
                slot = db.scalar(
                    text(
                        "INSERT INTO slots (owner_id, start, duration_minutes, format, online) "
                        "VALUES (:owner, :start, 60, 'technical', true) RETURNING id"
                    ),
                    {"owner": anna, "start": start + timedelta(hours=hours)},
                )
                db.execute(
                    text(
                        "INSERT INTO bookings (slot_id, booker_id, status, setup_reminded_at) "
                        "VALUES (:slot, :booker, :status, :reminded)"
                    ),
                    {
                        "slot": slot,
                        "booker": ben,
                        "status": status,
                        "reminded": datetime.now(UTC) if reminded else None,
                    },
                )
        command.upgrade(config, "b3e8d1f4a6c2")
        with in_schema.connect() as db:
            rows = set(db.execute(text("SELECT name, hour, n FROM rate_counts")).all())
        deadline = (start - timedelta(hours=24)).replace(minute=0)
        assert rows == {("mails", deadline, 2), ("session_mails", deadline, 2)}


@pytest.mark.skipif(not POSTGRES_URL, reason="needs TEST_DATABASE_URL (Postgres)")
def test_49_slots_from_before_get_the_profiles_languages_and_its_only_track(monkeypatch):
    """#49: existing slots get the languages of their owner's profile, and its track if it has only
    one. With several the track stays empty, and the search checks the profile as before.

    Review CS 2 of #59: deleted and booked slots get them too (the overview and the rating show
    them), and the downgrade takes both columns away and keeps every slot and booking; the
    migration runs up again afterwards. Approval of #59: the check takes every track of the code
    and refuses any other, after the first upgrade and after down and up again (dropping the
    column drops the constraint on Postgres, so only an insert shows that the upgrade made it)."""
    with own_schema(monkeypatch) as (config, in_schema):
        command.upgrade(config, "b3e8d1f4a6c2")
        start = datetime.now(UTC) + timedelta(days=2)
        with in_schema.begin() as db:
            anna, ben = db.scalars(
                text(
                    "INSERT INTO users (email, password_hash) VALUES "
                    "('anna@student.unisg.ch', 'x'), ('ben@student.unisg.ch', 'x') RETURNING id"
                )
            ).all()
            for student, tracks, languages in (
                (anna, ["consulting"], ["de", "en"]),
                (ben, ["law", "consulting"], ["en"]),
            ):
                db.execute(
                    text(
                        "INSERT INTO profiles (student_id, name, programme, semester, tracks, "
                        "languages, internships_tier1, internships_tier2, internships_tier3, "
                        "internship_firms, target_firms) VALUES (:id, 'X', 'BWL', 3, "
                        "CAST(:tracks AS jsonb), CAST(:languages AS jsonb), 0, 0, 0, '[]', '[]')"
                    ),
                    {
                        "id": student,
                        "tracks": json.dumps(tracks),
                        "languages": json.dumps(languages),
                    },
                )
            slots = {
                name: db.scalar(
                    text(
                        "INSERT INTO slots (owner_id, start, duration_minutes, format, online, "
                        "deleted_at) VALUES (:owner, :start, 90, 'case_study', true, :deleted) "
                        "RETURNING id"
                    ),
                    {
                        "owner": owner,
                        "start": start + timedelta(hours=hours),
                        "deleted": datetime.now(UTC) if name == "deleted" else None,
                    },
                )
                for name, owner, hours in (
                    ("free", anna, 0),
                    ("deleted", anna, 3),
                    ("booked", anna, 6),
                    ("several tracks", ben, 0),
                )
            }
            db.execute(
                text(
                    "INSERT INTO bookings (slot_id, booker_id, status) "
                    "VALUES (:slot, :ben, 'active')"
                ),
                {"slot": slots["booked"], "ben": ben},
            )
        command.upgrade(config, "3d3aa480ce63")
        with in_schema.connect() as db:
            rows = db.execute(text("SELECT id, track, languages FROM slots")).all()
        consulting = ("consulting", ["de", "en"])
        assert {slot: (track, languages) for slot, track, languages in rows} == {
            slots["free"]: consulting,
            slots["deleted"]: consulting,
            slots["booked"]: consulting,
            slots["several tracks"]: (None, ["en"]),
        }
        checked = check_tracks(in_schema, anna, start)

        command.downgrade(config, "b3e8d1f4a6c2")
        with in_schema.connect() as db:
            columns = set(
                db.scalars(
                    text(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_schema = current_schema() AND table_name = 'slots'"
                    )
                )
            )
            kept = set(db.scalars(text("SELECT id FROM slots")))
            booking = db.execute(text("SELECT slot_id, status FROM bookings")).one()
        assert not {"track", "languages"} & columns
        assert kept == set(slots.values()) | checked
        assert tuple(booking) == (slots["booked"], "active")
        command.upgrade(config, "3d3aa480ce63")
        check_tracks(in_schema, anna, start + timedelta(days=1))


def check_tracks(engine: Engine, owner: int, start: datetime) -> set[int]:
    """#49, approval of #59: a slot takes every track of the code and no other one. Returns the
    slots it inserted."""
    insert = text(
        "INSERT INTO slots (owner_id, start, duration_minutes, format, online, track) "
        "VALUES (:owner, :start, 90, 'case_study', true, :track) RETURNING id"
    )
    made = set()
    with engine.begin() as db:
        for i, track in enumerate(Track):
            at = start + timedelta(hours=10 + i)
            made.add(db.scalar(insert, {"owner": owner, "start": at, "track": track.value}))
    with pytest.raises(IntegrityError, match="ck_slots_slot_track"), engine.begin() as db:
        db.execute(insert, {"owner": owner, "start": start + timedelta(hours=30), "track": "admin"})
    return made


@pytest.mark.skipif(not POSTGRES_URL, reason="needs TEST_DATABASE_URL (Postgres)")
def test_50_the_link_from_before_becomes_the_first_calendar_with_its_busy_times(monkeypatch):
    """#50: the link in calendar_settings becomes a row of calendar_sources, with its state in
    the tick, and its busy times point to it; busy times without a link are dropped. Down again,
    each student's first calendar goes back, and the busy times of the others are deleted."""
    with own_schema(monkeypatch) as (config, in_schema):
        command.upgrade(config, "3d3aa480ce63")
        now = datetime.now(UTC).replace(microsecond=0)
        start = now + timedelta(days=2)
        link = "https://calendar.example/anna.ics"
        with in_schema.begin() as db:
            anna, ben = db.scalars(
                text(
                    "INSERT INTO users (email, password_hash) VALUES "
                    "('anna@student.unisg.ch', 'x'), ('ben@student.unisg.ch', 'x') RETURNING id"
                )
            ).all()
            db.execute(
                text(
                    "INSERT INTO calendar_settings (student_id, source_url, source_connected_at, "
                    "source_synced_at, source_error, source_failing_mailed_at, source_seconds) "
                    "VALUES (:anna, :link, :connected, :synced, 'Too slow.', :synced, 1.5), "
                    "(:ben, NULL, NULL, NULL, NULL, NULL, NULL)"
                ),
                {
                    "anna": anna,
                    "ben": ben,
                    "link": link,
                    "connected": now - timedelta(days=3),
                    "synced": now - timedelta(hours=30),
                },
            )
            for student in (anna, ben):  # Ben's without a link
                db.execute(
                    text("INSERT INTO busy_times (student_id, starts, ends) VALUES (:id, :s, :e)"),
                    {"id": student, "s": start, "e": start + timedelta(hours=1)},
                )
        command.upgrade(config, "3e5fadf1234b")
        with in_schema.connect() as db:
            [source] = db.execute(
                text(
                    "SELECT id, student_id, url, name, connected_at, synced_at, error, "
                    "failing_mailed_at, seconds FROM calendar_sources"
                )
            ).all()
            busy = db.execute(text("SELECT student_id, source_id FROM busy_times")).all()
        synced = now - timedelta(hours=30)
        assert tuple(source)[1:] == (
            anna,
            link,
            None,
            now - timedelta(days=3),
            synced,
            "Too slow.",
            synced,
            1.5,
        )
        assert busy == [(anna, source.id)]

        with in_schema.begin() as db:
            second = db.scalar(
                text(
                    "INSERT INTO calendar_sources (student_id, url, connected_at) "
                    "VALUES (:anna, 'https://calendar.example/work.ics', now()) RETURNING id"
                ),
                {"anna": anna},
            )
            db.execute(
                text(
                    "INSERT INTO busy_times (student_id, source_id, starts, ends) "
                    "VALUES (:anna, :second, :s, :e)"
                ),
                {
                    "anna": anna,
                    "second": second,
                    "s": start + timedelta(hours=5),
                    "e": start + timedelta(hours=6),
                },
            )
        command.downgrade(config, "3d3aa480ce63")
        with in_schema.connect() as db:
            back = db.execute(
                text(
                    "SELECT student_id, source_url, source_error, source_seconds "
                    "FROM calendar_settings ORDER BY student_id"
                )
            ).all()
            busy = db.execute(text("SELECT student_id, starts FROM busy_times")).all()
        assert back == [(anna, link, "Too slow.", 1.5), (ben, None, None, None)]
        assert busy == [(anna, start)]


@pytest.mark.skipif(not POSTGRES_URL, reason="needs TEST_DATABASE_URL (Postgres)")
def test_54_agreed_cancellations_and_proposals_come_and_go(monkeypatch):
    """#54: a cancellation both agreed to is stored as such, a session has one proposal at most,
    and an ended session keeps when. Down again, an agreed cancellation is one by a student (the
    one who proposed it stays in cancelled_by), and the proposals and ends are dropped."""
    with own_schema(monkeypatch) as (config, in_schema):
        command.upgrade(config, "3e5fadf1234b")
        start = datetime.now(UTC).replace(microsecond=0) + timedelta(days=2)
        with in_schema.begin() as db:
            anna, ben = db.scalars(
                text(
                    "INSERT INTO users (email, password_hash) VALUES "
                    "('anna@student.unisg.ch', 'x'), ('ben@student.unisg.ch', 'x') RETURNING id"
                )
            ).all()
            slot = db.scalar(
                text(
                    "INSERT INTO slots (owner_id, start, duration_minutes, format, online) "
                    "VALUES (:anna, :start, 60, 'technical', true) RETURNING id"
                ),
                {"anna": anna, "start": start},
            )
            booking = db.scalar(
                text(
                    "INSERT INTO bookings (slot_id, booker_id, status) "
                    "VALUES (:slot, :ben, 'active') RETURNING id"
                ),
                {"slot": slot, "ben": ben},
            )
        command.upgrade(config, "5b8e2c7d9f14")
        with in_schema.begin() as db:
            db.execute(
                text(
                    "INSERT INTO session_proposals (booking_id, proposer_id, kind, start) "
                    "VALUES (:booking, :ben, 'time', :later)"
                ),
                {"booking": booking, "ben": ben, "later": start + timedelta(days=1)},
            )
            db.execute(
                text(
                    "UPDATE bookings SET status = 'cancelled', cancelled_by = :ben, "
                    "cancelled_at = now(), cancel_reason = 'agreed', ended_at = now(), "
                    "ended_by = :ben WHERE id = :booking"
                ),
                {"booking": booking, "ben": ben},
            )
        for wrong in (
            "INSERT INTO session_proposals (booking_id, proposer_id, kind) "
            "VALUES (:booking, :ben, 'cancel')",  # a second one for the session
            "UPDATE session_proposals SET kind = 'later'",
            "UPDATE bookings SET cancel_reason = 'whatever'",
            "UPDATE bookings SET ended_by = :booking + 1000000",  # nobody (review of #61)
        ):
            with pytest.raises(IntegrityError), in_schema.begin() as db:
                db.execute(text(wrong), {"booking": booking, "ben": ben})

        command.downgrade(config, "3e5fadf1234b")
        with in_schema.connect() as db:
            row = db.execute(text("SELECT cancel_reason, cancelled_by FROM bookings")).one()
            tables = db.scalars(
                text(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = current_schema()"
                )
            ).all()
            columns = db.scalars(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema = current_schema() AND table_name = 'bookings'"
                )
            ).all()
        assert tuple(row) == ("by_student", ben)
        assert "session_proposals" not in tables
        assert "ended_at" not in columns and "ended_by" not in columns


@pytest.mark.skipif(not POSTGRES_URL, reason="needs TEST_DATABASE_URL (Postgres)")
def test_54_a_database_with_the_first_version_of_the_migration_goes_down_and_up(monkeypatch):
    """Approval of #61 by CS 2: the review of #61 added bookings.ended_by to this migration after
    it had run on local databases, which then fail at every query on bookings. The way out the PR
    names, `alembic downgrade 3e5fadf1234b` and `upgrade head`, works for them too: the first
    version had everything but ended_by and its foreign key (git diff 06787b3)."""
    with own_schema(monkeypatch) as (config, in_schema):
        command.upgrade(config, "5b8e2c7d9f14")
        with in_schema.begin() as db:  # the first version of the migration
            db.execute(text("ALTER TABLE bookings DROP CONSTRAINT fk_bookings_ended_by_users"))
            db.execute(text("ALTER TABLE bookings DROP COLUMN ended_by"))
        command.downgrade(config, "3e5fadf1234b")
        command.upgrade(config, "5b8e2c7d9f14")
        with in_schema.connect() as db:
            columns = db.scalars(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema = current_schema() AND table_name = 'bookings'"
                )
            ).all()
            keys = db.scalars(
                text(
                    "SELECT constraint_name FROM information_schema.table_constraints "
                    "WHERE table_schema = current_schema() AND table_name = 'bookings' "
                    "AND constraint_type = 'FOREIGN KEY'"
                )
            ).all()
        assert "ended_at" in columns and "ended_by" in columns
        assert "fk_bookings_ended_by_users" in keys


@pytest.mark.skipif(not POSTGRES_URL, reason="needs TEST_DATABASE_URL (Postgres)")
def test_a12_changes_to_a_frozen_setup_and_joins_to_the_call_come_and_go(monkeypatch):
    """A12: one waiting change per session and one join per student and session; both tables
    start empty and are dropped again on the way down."""
    with own_schema(monkeypatch) as (config, in_schema):
        command.upgrade(config, "8c4f1a7e2d63")
        start = datetime.now(UTC).replace(microsecond=0) + timedelta(hours=3)
        with in_schema.begin() as db:
            anna, ben = db.scalars(
                text(
                    "INSERT INTO users (email, password_hash) VALUES "
                    "('anna@student.unisg.ch', 'x'), ('ben@student.unisg.ch', 'x') RETURNING id"
                )
            ).all()
            slot = db.scalar(
                text(
                    "INSERT INTO slots (owner_id, start, duration_minutes, format, online) "
                    "VALUES (:anna, :start, 60, 'technical', true) RETURNING id"
                ),
                {"anna": anna, "start": start},
            )
            booking = db.scalar(
                text(
                    "INSERT INTO bookings (slot_id, booker_id, status) "
                    "VALUES (:slot, :ben, 'active') RETURNING id"
                ),
                {"slot": slot, "ben": ben},
            )
            db.execute(
                text(
                    "INSERT INTO setup_proposals (booking_id, proposer_id, focus, online, "
                    "location, video_call, preparation) "
                    "VALUES (:booking, :ben, '', true, 'https://zoom.us/j/2', false, '')"
                ),
                {"booking": booking, "ben": ben},
            )
            db.execute(
                text("INSERT INTO call_joins (booking_id, student_id) VALUES (:booking, :ben)"),
                {"booking": booking, "ben": ben},
            )
        for wrong in (
            "INSERT INTO setup_proposals (booking_id, proposer_id, focus, online, location, "
            "video_call, preparation) VALUES (:booking, :ben, '', true, '', true, '')",
            "INSERT INTO call_joins (booking_id, student_id) VALUES (:booking, :ben)",
        ):
            with pytest.raises(IntegrityError), in_schema.begin() as db:
                db.execute(text(wrong), {"booking": booking, "ben": ben})

        command.downgrade(config, "5b8e2c7d9f14")
        with in_schema.connect() as db:
            tables = db.scalars(
                text(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = current_schema()"
                )
            ).all()
        assert "setup_proposals" not in tables
        assert "call_joins" not in tables
        assert "session_proposals" in tables


@pytest.mark.skipif(not POSTGRES_URL, reason="needs TEST_DATABASE_URL (Postgres)")
def test_53_old_ratings_keep_their_performance_and_new_ones_have_a_decimal(monkeypatch):
    """#53: performance becomes NUMERIC(2, 1). An old whole number stays (4 reads as 4.0), a mean
    like 3.7 is stored as it is, the check 1-5 still holds; the downgrade rounds half up."""
    with own_schema(monkeypatch) as (config, in_schema):
        command.upgrade(config, "e4a7c9d2f1b6")
        start = datetime.now(UTC).replace(microsecond=0) - timedelta(days=1)
        with in_schema.begin() as db:
            anna, ben = db.scalars(
                text(
                    "INSERT INTO users (email, password_hash) VALUES "
                    "('anna@student.unisg.ch', 'x'), ('ben@student.unisg.ch', 'x') RETURNING id"
                )
            ).all()
            slots = [
                db.scalar(
                    text(
                        "INSERT INTO slots (owner_id, start, duration_minutes, format, online) "
                        "VALUES (:anna, :start, 60, 'technical', true) RETURNING id"
                    ),
                    {"anna": anna, "start": start - timedelta(hours=i)},
                )
                for i in range(3)
            ]
            bookings = [
                db.scalar(
                    text(
                        "INSERT INTO bookings (slot_id, booker_id, status) "
                        "VALUES (:slot, :ben, 'active') RETURNING id"
                    ),
                    {"slot": slot, "ben": ben},
                )
                for slot in slots
            ]
            db.execute(
                text(
                    "INSERT INTO ratings (booking_id, rater_id, rated_id, submitted_at, no_show, "
                    "punctuality, engagement, preparation, performance, feedback) "
                    "VALUES (:booking, :ben, :anna, now(), false, 5, 4, 3, 4, 'Old')"
                ),
                {"booking": bookings[0], "ben": ben, "anna": anna},
            )
        command.upgrade(config, "a7d3f9c1e5b2")
        insert = text(
            "INSERT INTO ratings (booking_id, rater_id, rated_id, submitted_at, no_show, "
            "punctuality, engagement, preparation, performance, feedback) "
            "VALUES (:booking, :ben, :anna, now(), false, 5, 4, 3, :performance, 'New')"
        )
        with in_schema.begin() as db:
            db.execute(
                insert, {"booking": bookings[1], "ben": ben, "anna": anna, "performance": 3.5}
            )
        with pytest.raises(IntegrityError), in_schema.begin() as db:
            values = {"booking": bookings[2], "ben": ben, "anna": anna, "performance": 5.5}
            db.execute(insert, values)  # performance_range still holds
        with in_schema.connect() as db:
            got = db.execute(text("SELECT feedback, performance FROM ratings ORDER BY id")).all()
        assert [(f, float(p)) for f, p in got] == [("Old", 4.0), ("New", 3.5)]

        command.downgrade(config, "e4a7c9d2f1b6")
        with in_schema.connect() as db:
            got = db.execute(text("SELECT feedback, performance FROM ratings ORDER BY id")).all()
        assert [tuple(row) for row in got] == [("Old", 4), ("New", 4)]


@pytest.mark.skipif(not POSTGRES_URL, reason="needs TEST_DATABASE_URL (Postgres)")
def test_57_bookings_from_before_never_moved_and_a_move_keeps_when(monkeypatch):
    """#57: bookings.moved_at is NULL for the bookings from before, so FR-12 counts from the
    booking as until now, and keeps the time of a move. Down again, the column is gone and the
    bookings stay."""
    with own_schema(monkeypatch) as (config, in_schema):
        command.upgrade(config, "d8b2e6f4a1c9")
        start = datetime.now(UTC).replace(microsecond=0) + timedelta(days=2)
        with in_schema.begin() as db:
            anna, ben = db.scalars(
                text(
                    "INSERT INTO users (email, password_hash) VALUES "
                    "('anna@student.unisg.ch', 'x'), ('ben@student.unisg.ch', 'x') RETURNING id"
                )
            ).all()
            slot = db.scalar(
                text(
                    "INSERT INTO slots (owner_id, start, duration_minutes, format, online) "
                    "VALUES (:anna, :start, 60, 'technical', true) RETURNING id"
                ),
                {"anna": anna, "start": start},
            )
            db.execute(
                text(
                    "INSERT INTO bookings (slot_id, booker_id, status) "
                    "VALUES (:slot, :ben, 'active')"
                ),
                {"slot": slot, "ben": ben},
            )
        command.upgrade(config, "f872c9fc5616")
        moved = start - timedelta(hours=20)
        with in_schema.begin() as db:
            assert db.scalar(text("SELECT moved_at FROM bookings")) is None
            db.execute(text("UPDATE bookings SET moved_at = :moved"), {"moved": moved})
        with in_schema.connect() as db:
            assert db.scalar(text("SELECT moved_at FROM bookings")) == moved

        command.downgrade(config, "d8b2e6f4a1c9")
        with in_schema.connect() as db:
            columns = db.scalars(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema = current_schema() AND table_name = 'bookings'"
                )
            ).all()
            assert db.scalar(text("SELECT count(*) FROM bookings")) == 1
        assert "moved_at" not in columns


@pytest.mark.skipif(not POSTGRES_URL, reason="needs TEST_DATABASE_URL (Postgres)")
def test_18_existing_profiles_count_their_semester_from_today(monkeypatch):
    """#18: semester_term is the HSG semester of the day of the migration for the profiles from
    before, so their semester stays as it is today and counts on from there. Down again, the
    column is gone and the profile keeps the semester as entered."""
    with own_schema(monkeypatch) as (config, in_schema):
        command.upgrade(config, "c4a9e2f7b1d3")
        with in_schema.begin() as db:
            anna = db.scalar(
                text(
                    "INSERT INTO users (email, password_hash) "
                    "VALUES ('anna@student.unisg.ch', 'x') RETURNING id"
                )
            )
            db.execute(
                text(
                    "INSERT INTO profiles (student_id, name, programme, semester, tracks, "
                    "languages, internships_tier1, internships_tier2, internships_tier3, "
                    "internship_firms, target_firms) VALUES (:id, 'X', 'BWL', 3, '[]', '[]', "
                    "0, 0, 0, '[]', '[]')"
                ),
                {"id": anna},
            )
        command.upgrade(config, "e7d2a5c9f3b1")
        today = datetime.now(UTC).astimezone(ZURICH).date()
        with in_schema.connect() as db:
            row = db.execute(text("SELECT semester, semester_term FROM profiles")).one()
        assert tuple(row) == (3, hsg.term_of(today))
        assert hsg.current(row.semester, row.semester_term, today) == 3

        command.downgrade(config, "c4a9e2f7b1d3")
        with in_schema.connect() as db:
            assert db.scalar(text("SELECT semester FROM profiles")) == 3
            columns = db.scalars(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema = current_schema() AND table_name = 'profiles'"
                )
            ).all()
        assert "semester_term" not in columns


@pytest.mark.skipif(not POSTGRES_URL, reason="needs TEST_DATABASE_URL (Postgres)")
def test_120_existing_profiles_get_the_hsg_and_the_level_of_their_programme(monkeypatch):
    """#120: before, everyone was at the HSG, with a programme of its list; nothing else changes.
    Checked with every label of the list of that time, against domain/programmes.py."""
    with own_schema(monkeypatch) as (config, in_schema):
        command.upgrade(config, "e7d2a5c9f3b1")
        labels = [*sorted(HSG_LABELS), "BWL"]
        with in_schema.begin() as db:
            for i, label in enumerate(labels):
                db.execute(
                    text(
                        "WITH u AS (INSERT INTO users (email, password_hash) VALUES (:email, 'x') "
                        "RETURNING id) INSERT INTO profiles (student_id, name, programme, "
                        "semester, semester_term, tracks, languages, internships_tier1, "
                        "internships_tier2, internships_tier3, internship_firms, target_firms) "
                        "SELECT id, 'X', :label, 3, 4053, '[]', '[]', 0, 0, 0, '[]', '[]' FROM u"
                    ),
                    {"email": f"s{i}@student.unisg.ch", "label": label},
                )
        command.upgrade(config, "a4d9c6e1f7b3")
        with in_schema.connect() as db:
            rows = db.execute(text("SELECT programme, university, level, semester FROM profiles"))
            found = {row.programme: (row.university, row.level, row.semester) for row in rows}
        expected = {label: ("unisg.ch", level_of(label).value, 3) for label in HSG_LABELS}
        assert found == expected | {"BWL": ("unisg.ch", "other", 3)}
        with pytest.raises(IntegrityError), in_schema.begin() as db:
            db.execute(text("UPDATE profiles SET level = 'professor'"))
        # The version before still runs while the new one starts (runbook): it knows neither column.
        with in_schema.begin() as db:
            db.execute(
                text(
                    "WITH u AS (INSERT INTO users (email, password_hash) VALUES "
                    "('old@student.unisg.ch', 'x') RETURNING id) INSERT INTO profiles (student_id, "
                    "name, programme, semester, semester_term, tracks, languages, "
                    "internships_tier1, internships_tier2, internships_tier3, internship_firms, "
                    "target_firms) SELECT id, 'X', 'Old code', 3, 4053, '[]', '[]', 0, 0, 0, "
                    "'[]', '[]' FROM u"
                )
            )
            row = db.execute(
                text("SELECT university, level FROM profiles WHERE programme = 'Old code'")
            ).one()
        assert tuple(row) == ("unisg.ch", "other")
        # One account per ETH mailbox, also when two confirm at the same moment.
        with pytest.raises(IntegrityError), in_schema.begin() as db:
            db.execute(
                text(
                    "INSERT INTO users (email, password_hash) VALUES ('a@ethz.ch', 'x'), "
                    "('a@student.ethz.ch', 'x')"
                )
            )

        command.downgrade(config, "e7d2a5c9f3b1")
        with in_schema.connect() as db:
            kept = set(db.scalars(text("SELECT programme FROM profiles")))
            columns = db.scalars(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema = current_schema() AND table_name = 'profiles'"
                )
            ).all()
        assert kept == {*labels, "Old code"}
        assert not {"level", "university"} & set(columns)
        command.upgrade(config, "head")


@contextmanager
def own_schema(monkeypatch) -> Iterator[tuple[Config, Engine]]:
    """A schema of its own for the test of one migration, so the schema of the other tests stays
    as it is: the alembic config and an engine for that schema, dropped afterwards."""
    schema = f"migration_{uuid4().hex[:8]}"
    admin = create_engine(POSTGRES_URL)
    with admin.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    url = make_url(POSTGRES_URL).update_query_dict({"options": f"-csearch_path={schema}"})
    monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
    get_settings.cache_clear()  # migrations/env.py reads the URL from the settings
    config = Config()  # no alembic.ini: its logging setup would mute the loggers of other tests
    config.set_main_option("script_location", str(ROOT / "migrations"))
    in_schema = create_engine(url)
    try:
        yield config, in_schema
    finally:
        in_schema.dispose()
        get_settings.cache_clear()
        with admin.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin.dispose()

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

from app.config import get_settings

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
    one. With several the track stays empty, and the search checks the profile as before."""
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
            for student, tracks in ((anna, ["consulting"]), (ben, ["law", "consulting"])):
                db.execute(
                    text(
                        "INSERT INTO profiles (student_id, name, programme, semester, tracks, "
                        "languages, internships_tier1, internships_tier2, internships_tier3, "
                        "internship_firms, target_firms) VALUES (:id, 'X', 'BWL', 3, "
                        "CAST(:tracks AS jsonb), CAST(:languages AS jsonb), 0, 0, 0, '[]', '[]')"
                    ),
                    {"id": student, "tracks": json.dumps(tracks), "languages": '["de", "en"]'},
                )
                db.execute(
                    text(
                        "INSERT INTO slots (owner_id, start, duration_minutes, format, online) "
                        "VALUES (:owner, :start, 90, 'case_study', true)"
                    ),
                    {"owner": student, "start": start},
                )
        command.upgrade(config, "3d3aa480ce63")
        with in_schema.connect() as db:
            rows = db.execute(text("SELECT owner_id, track, languages FROM slots")).all()
        assert {owner: (track, languages) for owner, track, languages in rows} == {
            anna: ("consulting", ["de", "en"]),
            ben: (None, ["de", "en"]),
        }
        command.downgrade(config, "b3e8d1f4a6c2")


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

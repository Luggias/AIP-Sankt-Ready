"""The migrations form one line (review of PR #23 by CS 2).

Two branches that each add a migration on top of the same revision leave two heads once both are
merged, and `alembic upgrade head` then stops the CI and the start of the container with
"Multiple head revisions". This test fails first, with the two revisions in its message: the
branch merged later sets its `down_revision` to the head of the other one.
"""

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, make_url, text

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
    ahead, for the hour of the deadline, on mails and session_mails. Run in a schema of its own,
    from 7a1c4e9b2f30 up, so the schema of the other tests stays as it is."""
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
    finally:
        in_schema.dispose()
        get_settings.cache_clear()
        with admin.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin.dispose()

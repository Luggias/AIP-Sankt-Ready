"""The migrations form one line (review of PR #23 by CS 2).

Two branches that each add a migration on top of the same revision leave two heads once both are
merged, and `alembic upgrade head` then stops the CI and the start of the container with
"Multiple head revisions". This test fails first, with the two revisions in its message: the
branch merged later sets its `down_revision` to the head of the other one.
"""

from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory

ROOT = Path(__file__).resolve().parents[2]


def test_the_migrations_have_exactly_one_head():
    script = ScriptDirectory.from_config(Config(str(ROOT / "alembic.ini")))
    heads = script.get_heads()
    assert len(heads) == 1, f"Several migration heads, chain them: {heads}"

"""the HSG semester in which the profile's semester was right (#18)

The semester counts on by itself each February and August (domain/semester.py, proposal of
CS 2 on #18). Existing profiles count from the HSG semester of the day of the migration: their
semester is right as of today (agreed by CS 1 on #18, 29.11.2026). The formula is written out here
and not imported, so this migration stays as it is when domain/semester.py changes.

Revision ID: e7d2a5c9f3b1
Revises: c4a9e2f7b1d3
Create Date: 2026-12-10 18:30:00

"""

from collections.abc import Sequence
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e7d2a5c9f3b1"
down_revision: str | Sequence[str] | None = "c4a9e2f7b1d3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _term_today() -> int:
    """domain.semester.term_of for today in St. Gallen: +1 per HSG semester, August to January
    autumn, February to July spring."""
    today = datetime.now(UTC).astimezone(ZoneInfo("Europe/Zurich")).date()
    if today.month == 1:
        return 2 * (today.year - 1) + 1
    return 2 * today.year + (1 if today.month >= 8 else 0)


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("profiles", sa.Column("semester_term", sa.SmallInteger(), nullable=True))
    op.execute(sa.text("UPDATE profiles SET semester_term = :term").bindparams(term=_term_today()))
    op.alter_column("profiles", "semester_term", nullable=False)


def downgrade() -> None:
    """Downgrade schema. The semester stays as it was entered, without what it counted since."""
    op.drop_column("profiles", "semester_term")

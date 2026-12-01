"""#32: how long reading a connected calendar took at worst lately (FR-32, fairness in the tick)

Written by hand. Re-hung onto a2b8736c8032 (FR-13, #39) after #39 was merged first; it
changes another table, so the order does not matter.

Revision ID: 7a1c4e9b2f30
Revises: a2b8736c8032
Create Date: 2026-11-30 21:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "7a1c4e9b2f30"
down_revision: str | Sequence[str] | None = "a2b8736c8032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("calendar_settings", sa.Column("source_seconds", sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column("calendar_settings", "source_seconds")

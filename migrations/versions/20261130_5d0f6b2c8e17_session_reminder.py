"""FR-9: when both were reminded of the session (package H)

Written by hand. Like the other CS 2 migrations it hangs on c3e8a1f05b92; whichever PR merges
later points its down_revision at the head before it.

Revision ID: 5d0f6b2c8e17
Revises: c3e8a1f05b92
Create Date: 2026-11-30 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "5d0f6b2c8e17"
down_revision: str | Sequence[str] | None = "c3e8a1f05b92"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("bookings", sa.Column("reminded_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("bookings", "reminded_at")

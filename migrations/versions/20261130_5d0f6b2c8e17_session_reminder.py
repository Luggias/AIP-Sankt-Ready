"""FR-9: when both were reminded of the session (package H)

Written by hand. After #28 and #14 it hangs on the head of main (9d41c7e2b8a6).

Revision ID: 5d0f6b2c8e17
Revises: 9d41c7e2b8a6
Create Date: 2026-11-30 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "5d0f6b2c8e17"
down_revision: str | Sequence[str] | None = "9d41c7e2b8a6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("bookings", sa.Column("reminded_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("bookings", "reminded_at")

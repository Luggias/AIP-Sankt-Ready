"""Package H: when the student was told that their calendar cannot be read (FR-31, #24)

Written by hand.

Revision ID: 6ce774e61946
Revises: 5d0f6b2c8e17
Create Date: 2026-11-30 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "6ce774e61946"
down_revision: str | Sequence[str] | None = "5d0f6b2c8e17"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "calendar_settings",
        sa.Column("source_failing_mailed_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("calendar_settings", "source_failing_mailed_at")

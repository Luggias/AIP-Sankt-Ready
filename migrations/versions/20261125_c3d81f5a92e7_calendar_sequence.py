"""calendar sequence per booking (FR-36, FR-37)

Calendar invitations by mail carry a SEQUENCE; every change or cancellation sends a higher one.
Written by hand.

Revision ID: c3d81f5a92e7
Revises: c3e8a1f05b92 (re-chained after #23, review of PR #23 by CS 2)
Create Date: 2026-11-25 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c3d81f5a92e7"
down_revision: str | Sequence[str] | None = "c3e8a1f05b92"  # after the video call (#23)
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "bookings",
        sa.Column("calendar_sequence", sa.Integer(), server_default="0", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("bookings", "calendar_sequence")

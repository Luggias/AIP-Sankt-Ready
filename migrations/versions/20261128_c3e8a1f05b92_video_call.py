"""video call in the app (ADR-0006)

The setup can choose the app's own video call instead of a link; each booking keeps the name of
its Zoom session; each student accepts the notice on Zoom once. Written by hand.

Revision ID: c3e8a1f05b92
Revises: b7c2e19d4a31
Create Date: 2026-11-28 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c3e8a1f05b92"
down_revision: str | Sequence[str] | None = "b7c2e19d4a31"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "booking_setups",
        sa.Column("video_call", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column("bookings", sa.Column("call_topic", sa.String(length=64), nullable=True))
    op.add_column("users", sa.Column("call_notice_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "call_notice_at")
    op.drop_column("bookings", "call_topic")
    op.drop_column("booking_setups", "video_call")

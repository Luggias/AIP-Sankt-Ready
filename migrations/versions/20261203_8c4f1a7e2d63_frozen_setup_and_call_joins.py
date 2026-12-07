"""Frozen setup after FR-12's deadline, joins to the video call (A12, after #54)

Written by hand.
- setup_proposals: a change to a setup both agreed to, made within 24 h of the start; it waits for
  the partner instead of replacing the agreed setup. At most one per session.
- call_joins: a student's first token for the session's video call; who joined by 15 minutes after
  the start cannot be reported as a no-show.

Nothing to migrate: both start empty. Sessions that already started have no joins, so a no-show
report stays possible for them as before.

Revision ID: 8c4f1a7e2d63
Revises: c5f2a9e7d3b1 (was 5b8e2c7d9f14; #68 came first on main)
Create Date: 2026-12-03 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "8c4f1a7e2d63"
down_revision: str | Sequence[str] | None = "c5f2a9e7d3b1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "setup_proposals",
        sa.Column("booking_id", sa.Integer(), nullable=False),
        sa.Column("proposer_id", sa.Integer(), nullable=False),
        sa.Column("focus", sa.String(length=200), nullable=False),
        sa.Column("online", sa.Boolean(), nullable=False),
        sa.Column("location", sa.String(length=500), nullable=False),
        sa.Column("video_call", sa.Boolean(), nullable=False),
        sa.Column("preparation", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["booking_id"],
            ["bookings.id"],
            name=op.f("fk_setup_proposals_booking_id_bookings"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["proposer_id"],
            ["users.id"],
            name=op.f("fk_setup_proposals_proposer_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("booking_id", name=op.f("pk_setup_proposals")),
    )
    op.create_table(
        "call_joins",
        sa.Column("booking_id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column(
            "joined_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["booking_id"],
            ["bookings.id"],
            name=op.f("fk_call_joins_booking_id_bookings"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["users.id"],
            name=op.f("fk_call_joins_student_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("booking_id", "student_id", name=op.f("pk_call_joins")),
    )


def downgrade() -> None:
    op.drop_table("call_joins")
    op.drop_table("setup_proposals")

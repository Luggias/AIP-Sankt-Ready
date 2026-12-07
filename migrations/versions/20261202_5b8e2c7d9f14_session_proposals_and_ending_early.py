"""Propose a new time or a cancellation, end a session early (#54, weekly of 2.12.2026)

Written by hand.
- session_proposals: the open proposal of a session, at most one (a new time or a cancellation).
- bookings.ended_at: one of the two ended the session early, for both; ended_by: who (review of
  #61 by CS 2: the page says it, which helps if a no-show is disputed).
- cancel_reason gets "agreed": a cancellation both agreed to, without points.

The downgrade turns cancellations both agreed to into ones by a student (the one who proposed
stays in cancelled_by); they keep no point, since none was given.

Revision ID: 5b8e2c7d9f14
Revises: 3e5fadf1234b
Create Date: 2026-12-02 23:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "5b8e2c7d9f14"
down_revision: str | Sequence[str] | None = "3e5fadf1234b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

REASONS = ("by_student", "setup_timeout", "suspension")


def _reasons(*values: str) -> str:
    return "cancel_reason IN ({})".format(", ".join(f"'{v}'" for v in values))


def upgrade() -> None:
    op.create_table(
        "session_proposals",
        sa.Column("booking_id", sa.Integer(), nullable=False),
        sa.Column("proposer_id", sa.Integer(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
                "time",
                "cancel",
                name="proposal_kind",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("start", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["booking_id"],
            ["bookings.id"],
            name=op.f("fk_session_proposals_booking_id_bookings"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["proposer_id"],
            ["users.id"],
            name=op.f("fk_session_proposals_proposer_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("booking_id", name=op.f("pk_session_proposals")),
    )
    op.add_column("bookings", sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("bookings", sa.Column("ended_by", sa.Integer(), nullable=True))
    op.create_foreign_key(
        op.f("fk_bookings_ended_by_users"),
        "bookings",
        "users",
        ["ended_by"],
        ["id"],
        ondelete="SET NULL",
    )
    op.drop_constraint(op.f("ck_bookings_cancel_reason"), "bookings", type_="check")
    op.create_check_constraint(
        op.f("ck_bookings_cancel_reason"), "bookings", _reasons(*REASONS, "agreed")
    )


def downgrade() -> None:
    op.execute("UPDATE bookings SET cancel_reason = 'by_student' WHERE cancel_reason = 'agreed'")
    op.drop_constraint(op.f("ck_bookings_cancel_reason"), "bookings", type_="check")
    op.create_check_constraint(op.f("ck_bookings_cancel_reason"), "bookings", _reasons(*REASONS))
    # IF EXISTS: ended_by came with the review of #61 by CS 2, after this migration had run on
    # local databases. One with the first version goes down too, then `alembic upgrade head`
    # gives it ended_by (approval of #61 by CS 2; without it the whole downgrade failed).
    op.execute("ALTER TABLE bookings DROP CONSTRAINT IF EXISTS fk_bookings_ended_by_users")
    op.execute("ALTER TABLE bookings DROP COLUMN IF EXISTS ended_by")
    op.drop_column("bookings", "ended_at")
    op.drop_table("session_proposals")

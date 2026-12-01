"""#32, review of PR #35 by CS 2: pending mails of the tick, daily budgets in the database

pending_notices: a mail about a session the tick cancelled (FR-12, FR-29), written with the
cancellation and deleted when it goes out, so a mail over the budget waits for a later tick.
rate_counts: the daily budgets of rate_limit.py per hour, so they hold when the container
restarts. Written by hand.

Bookings whose FR-12 reminder went out before this version paid for the two reminders only; their
two cancellations go without a check (jobs._notice_mail). They are paid here, for the hour of
their deadline, like setup_deadlines does from now on (third review of PR #35 by CS 2).

Revision ID: b3e8d1f4a6c2
Revises: 7a1c4e9b2f30
Create Date: 2026-12-01 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b3e8d1f4a6c2"
down_revision: str | Sequence[str] | None = "7a1c4e9b2f30"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "pending_notices",
        sa.Column("booking_id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
                "setup_cancelled",
                "partner_suspended",
                "suspended",
                name="notice_kind",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["booking_id"],
            ["bookings.id"],
            name=op.f("fk_pending_notices_booking_id_bookings"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["users.id"],
            name=op.f("fk_pending_notices_student_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("booking_id", "student_id", name=op.f("pk_pending_notices")),
    )
    op.create_table(
        "rate_counts",
        sa.Column("name", sa.String(length=40), nullable=False),
        sa.Column("hour", sa.DateTime(timezone=True), nullable=False),
        sa.Column("n", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("name", "hour", name=op.f("pk_rate_counts")),
    )
    if op.get_bind().dialect.name == "postgresql":  # the budgets count in memory elsewhere
        op.execute(
            """
            INSERT INTO rate_counts (name, hour, n)
            SELECT budget.name,
                   date_trunc('hour', (slots.start - interval '24 hours') AT TIME ZONE 'UTC')
                       AT TIME ZONE 'UTC',
                   2 * count(*)
            FROM bookings
            JOIN slots ON slots.id = bookings.slot_id
            CROSS JOIN (VALUES ('mails'), ('session_mails')) AS budget (name)
            WHERE bookings.status = 'active'
              AND bookings.setup_reminded_at IS NOT NULL
              AND slots.start > now()
            GROUP BY 1, 2
            """
        )


def downgrade() -> None:
    op.drop_table("rate_counts")
    op.drop_table("pending_notices")

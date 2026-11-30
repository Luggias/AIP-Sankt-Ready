"""suspension notices (package G, FR-27)

The mail «Your suspension has ended» goes once per suspension: the tick remembers who it saw
suspended, until when, when it sent the mail, and how often and when sending it last
failed. Generated with autogenerate, then tidied.

Revision ID: 8f523a1619bf
Revises: c3e8a1f05b92
Create Date: 2026-11-29 23:54:43.534431

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "8f523a1619bf"
down_revision: str | Sequence[str] | None = "c3e8a1f05b92"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "suspension_notices",
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lifted_mail_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lifted_mail_tries", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("lifted_mail_tried_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["users.id"],
            name=op.f("fk_suspension_notices_student_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("student_id", name=op.f("pk_suspension_notices")),
    )


def downgrade() -> None:
    op.drop_table("suspension_notices")

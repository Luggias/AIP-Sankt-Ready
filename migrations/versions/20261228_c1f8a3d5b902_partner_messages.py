"""partner messages (#91)

A new table only, so the version before runs on without it (docs/runbook.md).

Revision ID: c1f8a3d5b902
Revises: e7d2a5c9f3b1
Create Date: 2026-12-28

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c1f8a3d5b902"
down_revision: str | Sequence[str] | None = "e7d2a5c9f3b1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "partner_messages",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("sender_id", sa.Integer(), nullable=False),
        sa.Column("recipient_id", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "length(text) BETWEEN 1 AND 1000", name=op.f("ck_partner_messages_text_length")
        ),
        sa.CheckConstraint(
            "sender_id <> recipient_id", name=op.f("ck_partner_messages_not_to_oneself")
        ),
        sa.ForeignKeyConstraint(
            ["sender_id"],
            ["users.id"],
            name=op.f("fk_partner_messages_sender_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["recipient_id"],
            ["users.id"],
            name=op.f("fk_partner_messages_recipient_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_partner_messages")),
    )
    op.create_index(
        "ix_partner_messages_pair", "partner_messages", ["sender_id", "recipient_id", "id"]
    )
    op.create_index(
        "ix_partner_messages_unread",
        "partner_messages",
        ["recipient_id"],
        postgresql_where=sa.text("read_at IS NULL"),
    )


def downgrade() -> None:
    """Downgrade schema. The messages are lost."""
    op.drop_table("partner_messages")

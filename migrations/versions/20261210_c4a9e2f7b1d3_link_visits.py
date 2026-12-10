"""link_visits: how often a short link of ours was opened per day (app/api/links.py)

Wish CS 1 (10.12.2026): the QR code on the HSG info screens points to /s/screen, and we want to
know how many came through it. One row per source and day, only the number.

Revision ID: c4a9e2f7b1d3
Revises: b6e1d4a8c2f7
Create Date: 2026-12-10 18:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c4a9e2f7b1d3"
down_revision: str | Sequence[str] | None = "b6e1d4a8c2f7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "link_visits",
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("n", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("source", "day"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("link_visits")

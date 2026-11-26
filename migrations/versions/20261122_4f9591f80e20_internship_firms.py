"""internship firms

FR-3b: the profile keeps the firms of completed internships; the tier counts are derived from
them (domain.firms.count_tiers) instead of being typed in. Existing profiles get an empty list.

Revision ID: 4f9591f80e20
Revises: 9a83627a515c
Create Date: 2026-11-22 22:10:25.945812

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "4f9591f80e20"
down_revision: str | Sequence[str] | None = "9a83627a515c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "profiles",
        sa.Column(
            "internship_firms",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
            server_default="[]",
        ),
    )
    op.alter_column("profiles", "internship_firms", server_default=None)


def downgrade() -> None:
    op.drop_column("profiles", "internship_firms")

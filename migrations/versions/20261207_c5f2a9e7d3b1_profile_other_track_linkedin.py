"""#51: which track "Other" is, and the LinkedIn link of a profile

Both optional and empty for existing profiles. A profile with "Other" but no text still loads
(schemas.ProfileOut); the text is asked for when the profile is saved next (ProfileIn).

Revision ID: c5f2a9e7d3b1
Revises: 5b8e2c7d9f14
Create Date: 2026-12-07 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c5f2a9e7d3b1"
down_revision: str | Sequence[str] | None = "5b8e2c7d9f14"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("profiles", sa.Column("other_track", sa.String(length=40), nullable=True))
    op.add_column("profiles", sa.Column("linkedin_url", sa.String(length=400), nullable=True))


def downgrade() -> None:
    op.drop_column("profiles", "linkedin_url")
    op.drop_column("profiles", "other_track")

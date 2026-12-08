"""performance as a number with one decimal (#53, issue #58)

The performance of a rating is now the mean of the feedback sheet (performance_of of BWL 3), e.g.
3.7. A SmallInteger would round or cut it off without an error, so the column becomes
NUMERIC(2, 1). Old ratings keep their whole number (4 becomes 4.0). The check performance_range
(1 to 5) stays as it is.

The downgrade rounds back to whole numbers (half up, as Postgres rounds NUMERIC): a 3.5 becomes 4.

Revision ID: a7d3f9c1e5b2
Revises: e4a7c9d2f1b6
Create Date: 2026-12-08 09:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a7d3f9c1e5b2"
down_revision: str | Sequence[str] | None = "e4a7c9d2f1b6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column(
        "ratings",
        "performance",
        type_=sa.Numeric(2, 1),
        existing_type=sa.SmallInteger(),
        existing_nullable=True,
        postgresql_using="performance::numeric(2, 1)",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.alter_column(
        "ratings",
        "performance",
        type_=sa.SmallInteger(),
        existing_type=sa.Numeric(2, 1),
        existing_nullable=True,
        postgresql_using="round(performance)::smallint",
    )

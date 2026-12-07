"""who declined the calendar invitation of a booking (#66)

A signed reply «declined» to an invitation marks the student: the session page says so and offers
to send the entry again, and the student gets one mail that the session still takes place. False
for every existing booking: until now the replies were dropped (#46).

Revision ID: e4a7c9d2f1b6
Revises: 8c4f1a7e2d63 (was b3e8d1f4a6c2, then 3d3aa480ce63, 5b8e2c7d9f14 and c5f2a9e7d3b1; #59, #60,
#61, #68 and #62 came first on main)
Create Date: 2026-12-03 12:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'e4a7c9d2f1b6'
down_revision: str | Sequence[str] | None = '8c4f1a7e2d63'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'bookings', sa.Column('owner_declined', sa.Boolean(), server_default=sa.text('false'), nullable=False)
    )
    op.add_column(
        'bookings', sa.Column('booker_declined', sa.Boolean(), server_default=sa.text('false'), nullable=False)
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('bookings', 'booker_declined')
    op.drop_column('bookings', 'owner_declined')

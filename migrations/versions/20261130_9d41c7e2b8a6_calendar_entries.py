"""who has the calendar entry of a booking from an invitation (FR-37)

A cancellation removes the entry from whoever got an invitation, also after they turned
invitations off; turning them on or off sends or removes the entries of upcoming sessions
(review of PR #14 by CS 2, third round). Before this, invitations were not deployed, so false is
right for every existing booking.

Revision ID: 9d41c7e2b8a6
Revises: 55bdcaa4b552
Create Date: 2026-11-30 09:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = '9d41c7e2b8a6'
down_revision: str | Sequence[str] | None = '55bdcaa4b552'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'bookings', sa.Column('owner_invited', sa.Boolean(), server_default=sa.text('false'), nullable=False)
    )
    op.add_column(
        'bookings', sa.Column('booker_invited', sa.Boolean(), server_default=sa.text('false'), nullable=False)
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('bookings', 'booker_invited')
    op.drop_column('bookings', 'owner_invited')

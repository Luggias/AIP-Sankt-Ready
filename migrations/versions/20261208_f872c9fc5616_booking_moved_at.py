"""when a session last moved (#57, after #54)

BWL 2's setup_status (#63) counts FR-12's deadline from the later of the booking and the last
accepted new time: moved to less than 24 h before the new start, the setup has no deadline, like a
booking made then. NULL for every existing booking, also one that moved before: the app did not
keep when, so FR-12 counts from the booking, as until now. Harmless: after a move the tick cancels
only once it has reminded again (jobs.setup_deadlines), and a session moved too late for that is
not reminded.

Revision ID: f872c9fc5616
Revises: d8b2e6f4a1c9 (was a7d3f9c1e5b2; #71 came first on main)
Create Date: 2026-12-08 12:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f872c9fc5616"
down_revision: str | Sequence[str] | None = "d8b2e6f4a1c9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("bookings", sa.Column("moved_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("bookings", "moved_at")

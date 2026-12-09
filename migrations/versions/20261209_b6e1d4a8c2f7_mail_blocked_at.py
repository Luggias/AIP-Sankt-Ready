"""since when Brevo blocks the student's address (runbook, NFR-5, «Abmelden-Link»)

Brevo puts an address on its block list after «Unsubscribe» in one of our mails and then drops
every mail to it. The tick copies the list onto the accounts (app/services/mail_blocks.py); NULL
for every existing account, filled by the first tick after the deploy.

Revision ID: b6e1d4a8c2f7
Revises: f3c7a1d9e5b4
Create Date: 2026-12-09 18:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b6e1d4a8c2f7"
down_revision: str | Sequence[str] | None = "f3c7a1d9e5b4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("users", sa.Column("mail_blocked_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("users", "mail_blocked_at")

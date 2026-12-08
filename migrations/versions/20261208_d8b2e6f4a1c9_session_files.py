"""PDFs for the preparation of a session (#55)

Up to 3 PDFs per student and booking (so up to 6), each at most 5 MB, as bytea. Deleted with the booking and with the
account (CASCADE); the tick deletes them 7 days after the session, a cancellation at once.

Revision ID: d8b2e6f4a1c9
Revises: a7d3f9c1e5b2
Create Date: 2026-12-08 15:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import app.models._columns


# revision identifiers, used by Alembic.
revision: str = 'd8b2e6f4a1c9'
down_revision: str | Sequence[str] | None = 'a7d3f9c1e5b2'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'session_files',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('booking_id', sa.Integer(), nullable=False),
        sa.Column('uploader_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('size', sa.Integer(), nullable=False),
        sa.Column('sha256', sa.String(length=64), nullable=False),
        sa.Column('content', sa.LargeBinary(), nullable=False),
        sa.Column(
            'created_at',
            app.models._columns.UtcDateTime(),
            server_default=sa.text('now()'),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ['booking_id'], ['bookings.id'], name=op.f('fk_session_files_booking_id_bookings'), ondelete='CASCADE'
        ),
        sa.ForeignKeyConstraint(
            ['uploader_id'], ['users.id'], name=op.f('fk_session_files_uploader_id_users'), ondelete='CASCADE'
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_session_files')),
    )
    op.create_index(op.f('ix_session_files_booking_id'), 'session_files', ['booking_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_session_files_booking_id'), table_name='session_files')
    op.drop_table('session_files')

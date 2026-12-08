"""deleting an account (#52)

A deleted account keeps its row in users without address and password, with deleted_at; the rows
of slots, bookings, ratings and points point to it. kept_points holds an HMAC of the address while
blacklist points of a deleted account can still count; registering the address again brings
them back.

Revision ID: f3c7a1d9e5b4
Revises: f872c9fc5616 (was d8b2e6f4a1c9; #72 came first on main)
Create Date: 2026-12-08 18:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import app.models._columns


# revision identifiers, used by Alembic.
revision: str = 'f3c7a1d9e5b4'
down_revision: str | Sequence[str] | None = 'f872c9fc5616'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('users', sa.Column('deleted_at', app.models._columns.UtcDateTime(), nullable=True))
    op.alter_column('users', 'email', existing_type=sa.String(length=254), nullable=True)
    op.alter_column('users', 'password_hash', existing_type=sa.String(length=255), nullable=True)
    op.create_table(
        'kept_points',
        sa.Column('email_key', sa.String(length=64), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('successor_id', sa.Integer(), nullable=True),
        sa.Column(
            'created_at',
            app.models._columns.UtcDateTime(),
            server_default=sa.text('now()'),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ['user_id'], ['users.id'], name=op.f('fk_kept_points_user_id_users'), ondelete='RESTRICT'
        ),
        sa.ForeignKeyConstraint(
            ['successor_id'], ['users.id'], name=op.f('fk_kept_points_successor_id_users'),
            ondelete='SET NULL',
        ),
        sa.PrimaryKeyConstraint('user_id', name=op.f('pk_kept_points')),
    )
    op.create_index(op.f('ix_kept_points_email_key'), 'kept_points', ['email_key'], unique=False)


def downgrade() -> None:
    """Downgrade schema. Deleted accounts have no address: they cannot go back to NOT NULL, so
    the downgrade gives them a placeholder that can never log in or register."""
    op.drop_index(op.f('ix_kept_points_email_key'), table_name='kept_points')
    op.drop_table('kept_points')
    op.execute(
        "UPDATE users SET email = 'deleted-' || id || '@invalid', password_hash = '!' "
        "WHERE email IS NULL"
    )
    op.alter_column('users', 'password_hash', existing_type=sa.String(length=255), nullable=False)
    op.alter_column('users', 'email', existing_type=sa.String(length=254), nullable=False)
    op.drop_column('users', 'deleted_at')

"""university and level of the profile (#120)

Until now only addresses of student.unisg.ch could register and the programme came from the list
of HSG programmes, so every profile gets the HSG, and its level follows from the label: every
Bachelor and Master says so, the Assessment Year is the first year of the Bachelor. Written out
here and not imported, so this migration stays as it is when domain/programmes.py changes.

Revision ID: a4d9c6e1f7b3
Revises: e7d2a5c9f3b1
Create Date: 2026-12-28 22:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a4d9c6e1f7b3"
down_revision: str | Sequence[str] | None = "e7d2a5c9f3b1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

LEVEL = sa.Enum(
    "bachelor", "master", "phd", "other", name="level", native_enum=False, length=32
)


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("profiles", sa.Column("level", LEVEL, server_default="other", nullable=False))
    op.add_column(
        "profiles",
        sa.Column("university", sa.String(length=40), server_default="unisg.ch", nullable=False),
    )
    op.execute(
        "UPDATE profiles SET level = CASE "
        "WHEN programme LIKE '%Master%' THEN 'master' "
        "WHEN programme LIKE 'Bachelor%' OR programme = 'Assessment Year' THEN 'bachelor' "
        "ELSE 'other' END"
    )
    op.create_check_constraint(
        op.f("ck_profiles_level"), "profiles", "level IN ('bachelor', 'master', 'phd', 'other')"
    )
    op.create_index(
        "uq_users_mailbox",
        "users",
        [sa.text("replace(email, '@student.ethz.ch', '@ethz.ch')")],
        unique=True,
    )


def downgrade() -> None:
    """Downgrade schema. Typed programmes stay as they are; the version before only checks the
    programme when a profile is saved."""
    op.drop_index("uq_users_mailbox", table_name="users")
    op.drop_constraint(op.f("ck_profiles_level"), "profiles", type_="check")
    op.drop_column("profiles", "university")
    op.drop_column("profiles", "level")

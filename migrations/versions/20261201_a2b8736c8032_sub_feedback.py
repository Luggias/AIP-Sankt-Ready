"""FR-13: feedback per point of a target track (issue #36)

Written by hand. Two columns in ratings: the track the rater chose (none for personal fit), and
the feedback sheet, per criterion {"score": 1-5, "comment": text}, each part optional, after
SUB_FEEDBACK per format and track in domain/ratings_blacklist.py (BWL 3, PR #42). The first draft
of this PR stored "strong", "ok" or "work_on" per point; the columns are the same. Existing
ratings have none.

Revision ID: a2b8736c8032
Revises: 6ce774e61946
Create Date: 2026-12-01 01:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a2b8736c8032"
down_revision: str | Sequence[str] | None = "6ce774e61946"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.add_column("ratings", sa.Column("track", sa.String(length=30), nullable=True))
    op.add_column(
        "ratings",
        sa.Column("sub_feedback", JSON, nullable=False, server_default=sa.text("'{}'")),
    )
    tracks = "'consulting', 'law', 'investment_banking', 'private_equity', 'other'"
    op.create_check_constraint(
        op.f("ck_ratings_track_known"), "ratings", f"track IS NULL OR track IN ({tracks})"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_ratings_track_known"), "ratings", type_="check")
    op.drop_column("ratings", "sub_feedback")
    op.drop_column("ratings", "track")

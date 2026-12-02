"""Track and languages per slot (#49, weekly of 2.12.2026)

Written by hand. A slot is now for one track of its owner's profile and for some of the profile's
languages; the search compares these instead of the profile's (#49, BWL 1 in #56).

Existing slots get the languages of their owner's profile, and its track if the profile has only
one. With several tracks the track stays NULL, which the search treats as before (any track of the
profile); such slots are gone within 90 days, the furthest a slot may lie ahead.

Revision ID: 3d3aa480ce63
Revises: b3e8d1f4a6c2
Create Date: 2026-12-02 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "3d3aa480ce63"
down_revision: str | Sequence[str] | None = "b3e8d1f4a6c2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
# A copy of domain.types.Track on 2.12.2026: a migration must not change when the code does.
TRACKS = "'consulting', 'law', 'investment_banking', 'private_equity', 'other'"


def upgrade() -> None:
    op.add_column("slots", sa.Column("track", sa.String(length=32), nullable=True))
    op.add_column(
        "slots", sa.Column("languages", JSON, nullable=False, server_default=sa.text("'[]'"))
    )
    op.create_check_constraint(op.f("ck_slots_slot_track"), "slots", f"track IN ({TRACKS})")

    bind = op.get_bind()
    profiles = sa.table(
        "profiles", sa.column("student_id"), sa.column("tracks", JSON), sa.column("languages", JSON)
    )
    slots = sa.table("slots", sa.column("owner_id"), sa.column("track"), sa.column("languages", JSON))
    for row in bind.execute(sa.select(profiles)).all():
        tracks = row.tracks or []
        bind.execute(
            slots.update()
            .where(slots.c.owner_id == row.student_id)
            .values(track=tracks[0] if len(tracks) == 1 else None, languages=row.languages or [])
        )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_slots_slot_track"), "slots", type_="check")
    op.drop_column("slots", "languages")
    op.drop_column("slots", "track")

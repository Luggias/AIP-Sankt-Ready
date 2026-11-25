"""format per slot, FR-12 reminder

Decided in Session 2 (docs/session-2-decisions.md): the format belongs to the slot, not to the
profile, and each format allows certain durations (domain.types.DURATIONS). Written by hand.

Existing slots get a format that fits their duration, preferring one their owner had chosen in
the profile: 90 min -> case study, 60 -> technical, otherwise personal fit (allowed for every
duration).

Revision ID: b7c2e19d4a31
Revises: 4f9591f80e20
Create Date: 2026-11-24 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b7c2e19d4a31"
down_revision: str | Sequence[str] | None = "4f9591f80e20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FORMATS = ("case_study", "technical", "personal_fit")
# A copy of domain.types.DURATIONS on 24.11.2026: a migration must not change when the code does.
DURATIONS = {"case_study": (90,), "technical": (60, 90), "personal_fit": (30, 45, 60, 90)}
JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def _format_for(duration: int, preferred: list[str]) -> str:
    for fmt in [*preferred, *FORMATS]:
        if duration in DURATIONS.get(fmt, ()):
            return fmt
    return "personal_fit"


def upgrade() -> None:
    op.add_column("slots", sa.Column("format", sa.String(length=32), nullable=True))
    bind = op.get_bind()
    slots = sa.table("slots", sa.column("id"), sa.column("owner_id"), sa.column("duration_minutes"))
    profiles = sa.table("profiles", sa.column("student_id"), sa.column("formats", JSON))
    preferred = {row.student_id: row.formats or [] for row in bind.execute(sa.select(profiles))}
    for row in bind.execute(sa.select(slots)).all():
        fmt = _format_for(row.duration_minutes, preferred.get(row.owner_id, []))
        bind.execute(
            sa.text("UPDATE slots SET format = :format WHERE id = :id"),
            {"format": fmt, "id": row.id},
        )
    with op.batch_alter_table("slots") as batch:
        batch.alter_column("format", existing_type=sa.String(length=32), nullable=False)
        batch.create_check_constraint(
            "slot_format", "format IN ('case_study', 'technical', 'personal_fit')"
        )
    with op.batch_alter_table("profiles") as batch:
        batch.drop_column("formats")
    op.add_column(
        "bookings", sa.Column("setup_reminded_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("bookings", "setup_reminded_at")
    op.add_column("profiles", sa.Column("formats", JSON, nullable=False, server_default="[]"))
    # Back to formats per profile: the formats of the student's slots, otherwise all three.
    bind = op.get_bind()
    by_owner: dict[int, set[str]] = {}
    for owner_id, fmt in bind.execute(sa.text("SELECT owner_id, format FROM slots")).all():
        by_owner.setdefault(owner_id, set()).add(fmt)
    profiles = sa.table("profiles", sa.column("student_id"), sa.column("formats", JSON))
    for (student_id,) in bind.execute(sa.text("SELECT student_id FROM profiles")).all():
        formats = [f for f in FORMATS if f in by_owner.get(student_id, set(FORMATS))]
        bind.execute(
            profiles.update().where(profiles.c.student_id == student_id).values(formats=formats)
        )
    op.alter_column("profiles", "formats", server_default=None)
    with op.batch_alter_table("slots") as batch:
        batch.drop_constraint(op.f("ck_slots_slot_format"), type_="check")
        batch.drop_column("format")

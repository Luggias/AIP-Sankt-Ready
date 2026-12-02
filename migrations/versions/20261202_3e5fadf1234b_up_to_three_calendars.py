"""Up to three connected calendars per student (#50, weekly of 2.12.2026)

Written by hand. The link of the connected calendar and what the tick knows about it move from
calendar_settings into a table of their own, calendar_sources, one row per calendar; busy_times
gets the calendar it comes from (source_id, CASCADE), so removing a calendar deletes its busy
times and a failure of one keeps those of the others.

The link a student connected before becomes their first calendar, with its busy times, error and
state in the tick; its name stays empty (the page shows the host of the link). Busy times without a
link do not exist (disconnecting deleted them) and are dropped. The downgrade keeps the first
calendar of each student and deletes the busy times of the others.

Revision ID: 3e5fadf1234b
Revises: 3d3aa480ce63
Create Date: 2026-12-02 21:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "3e5fadf1234b"
down_revision: str | Sequence[str] | None = "3d3aa480ce63"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TZ = sa.DateTime(timezone=True)
# The columns of calendar_settings that move, and their names in calendar_sources.
MOVED = {
    "source_url": "url",
    "source_connected_at": "connected_at",
    "source_synced_at": "synced_at",
    "source_error": "error",
    "source_failing_mailed_at": "failing_mailed_at",
    "source_seconds": "seconds",
}


def upgrade() -> None:
    op.create_table(
        "calendar_sources",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("name", sa.String(length=40), nullable=True),
        sa.Column("connected_at", TZ, nullable=False),
        sa.Column("synced_at", TZ, nullable=True),
        sa.Column("error", sa.String(length=200), nullable=True),
        sa.Column("failing_mailed_at", TZ, nullable=True),
        sa.Column("seconds", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["users.id"],
            name=op.f("fk_calendar_sources_student_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_calendar_sources")),
    )
    op.create_index(
        op.f("ix_calendar_sources_student_id"), "calendar_sources", ["student_id"], unique=False
    )

    settings = sa.table(
        "calendar_settings",
        sa.column("student_id", sa.Integer()),
        sa.column("source_url", sa.Text()),
        sa.column("source_connected_at", TZ),
        sa.column("source_synced_at", TZ),
        sa.column("source_error", sa.String()),
        sa.column("source_failing_mailed_at", TZ),
        sa.column("source_seconds", sa.Float()),
    )
    sources = sa.table(
        "calendar_sources",
        sa.column("id", sa.Integer()),
        sa.column("student_id", sa.Integer()),
        sa.column("url", sa.Text()),
        sa.column("connected_at", TZ),
        sa.column("synced_at", TZ),
        sa.column("error", sa.String()),
        sa.column("failing_mailed_at", TZ),
        sa.column("seconds", sa.Float()),
    )
    op.execute(
        sources.insert().from_select(
            ["student_id", *MOVED.values()],
            sa.select(
                settings.c.student_id,
                settings.c.source_url,
                sa.func.coalesce(settings.c.source_connected_at, sa.func.now()),
                settings.c.source_synced_at,
                settings.c.source_error,
                settings.c.source_failing_mailed_at,
                settings.c.source_seconds,
            ).where(settings.c.source_url.is_not(None)),
        )
    )

    op.add_column("busy_times", sa.Column("source_id", sa.Integer(), nullable=True))
    busy = sa.table(
        "busy_times", sa.column("student_id", sa.Integer()), sa.column("source_id", sa.Integer())
    )
    first = (
        sa.select(sa.func.min(sources.c.id))
        .where(sources.c.student_id == busy.c.student_id)
        .scalar_subquery()
    )
    op.execute(busy.update().values(source_id=first))
    op.execute(busy.delete().where(busy.c.source_id.is_(None)))
    with op.batch_alter_table("busy_times") as batch:
        batch.alter_column("source_id", existing_type=sa.Integer(), nullable=False)
        batch.create_foreign_key(
            op.f("fk_busy_times_source_id_calendar_sources"),
            "calendar_sources",
            ["source_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch.create_index(op.f("ix_busy_times_source_id"), ["source_id"], unique=False)

    with op.batch_alter_table("calendar_settings") as batch:
        for column in MOVED:
            batch.drop_column(column)


def downgrade() -> None:
    with op.batch_alter_table("calendar_settings") as batch:
        batch.add_column(sa.Column("source_url", sa.Text(), nullable=True))
        batch.add_column(sa.Column("source_connected_at", TZ, nullable=True))
        batch.add_column(sa.Column("source_synced_at", TZ, nullable=True))
        batch.add_column(sa.Column("source_error", sa.String(length=200), nullable=True))
        batch.add_column(sa.Column("source_failing_mailed_at", TZ, nullable=True))
        batch.add_column(sa.Column("source_seconds", sa.Float(), nullable=True))

    sources = sa.table(
        "calendar_sources",
        sa.column("id", sa.Integer()),
        sa.column("student_id", sa.Integer()),
        *(sa.column(name) for name in MOVED.values()),
    )
    settings = sa.table(
        "calendar_settings", sa.column("student_id", sa.Integer()), *(sa.column(c) for c in MOVED)
    )
    others = sources.alias("others")  # its own name, or the subquery binds to the outer table
    first = (
        sa.select(sa.func.min(others.c.id))
        .where(others.c.student_id == settings.c.student_id)
        .correlate(settings)
        .scalar_subquery()
    )
    op.execute(
        settings.update().values(
            {
                old: sa.select(sources.c[new])
                .where(sources.c.id == first)
                .correlate(settings)
                .scalar_subquery()
                for old, new in MOVED.items()
            }
        )
    )
    busy = sa.table(
        "busy_times", sa.column("student_id", sa.Integer()), sa.column("source_id", sa.Integer())
    )
    kept = (
        sa.select(sa.func.min(sources.c.id))
        .where(sources.c.student_id == busy.c.student_id)
        .scalar_subquery()
    )
    op.execute(busy.delete().where(busy.c.source_id != kept))

    with op.batch_alter_table("busy_times") as batch:
        batch.drop_index(op.f("ix_busy_times_source_id"))
        batch.drop_constraint(op.f("fk_busy_times_source_id_calendar_sources"), type_="foreignkey")
        batch.drop_column("source_id")
    op.drop_index(op.f("ix_calendar_sources_student_id"), table_name="calendar_sources")
    op.drop_table("calendar_sources")

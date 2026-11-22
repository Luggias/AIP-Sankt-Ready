"""Column helpers shared by the models."""

import enum
from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, Enum, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import mapped_column
from sqlalchemy.types import TypeDecorator

from app.db import utcnow

# JSONB on Postgres, plain JSON on SQLite (unit tests).
Json = JSON().with_variant(JSONB(), "postgresql")


class UtcDateTime(TypeDecorator):
    """timestamptz that only accepts aware datetimes and always returns them in UTC.

    Postgres returns times in the session's time zone, SQLite returns naive values. Both become
    aware UTC here, so the rule from domain/types.py holds no matter which database runs.
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError(f"naive datetime {value!r}: use aware UTC (domain/types.py)")
        return value.astimezone(UTC)

    def process_result_value(self, value: datetime | None, dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:  # SQLite
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)


def tz_datetime(**kwargs):
    """timestamptz column: all times are stored as aware UTC (see domain/types.py)."""
    return mapped_column(UtcDateTime(), **kwargs)


def created_at():
    """Set by Python for ORM inserts and by Postgres (``now()``) for plain SQL inserts, e.g. seed
    scripts (review of PR #2, finding R10)."""
    return mapped_column(UtcDateTime(), default=utcnow, server_default=func.now(), nullable=False)


def updated_at():
    return mapped_column(
        UtcDateTime(),
        default=utcnow,
        onupdate=utcnow,
        server_default=func.now(),
        nullable=False,
    )


def str_enum(enum_cls: type[enum.Enum], name: str) -> Enum:
    """Store the enum's value (e.g. "late_cancellation") as VARCHAR with a CHECK constraint."""
    return Enum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=32,
        values_callable=lambda cls: [m.value for m in cls],
    )


__all__ = ["Json", "UtcDateTime", "created_at", "datetime", "str_enum", "tz_datetime", "updated_at"]

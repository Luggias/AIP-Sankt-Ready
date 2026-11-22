"""Helpers for tests: build aware UTC datetimes without typing tzinfo each time.

from domain.testing import utc, zurich

utc(2026, 12, 10, 13)      # 10.12.2026 13:00 UTC
zurich(2026, 12, 10, 14)   # 10.12.2026 14:00 in St. Gallen -> 13:00 UTC
"""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

ZURICH = ZoneInfo("Europe/Zurich")


def utc(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    """A datetime in UTC."""
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


def zurich(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    """A local time in Zurich, converted to UTC (handles summer time)."""
    return datetime(year, month, day, hour, minute, tzinfo=ZURICH).astimezone(UTC)

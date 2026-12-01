"""Calendar of a student (CS 1): own feed, invitations, connected calendar. FR-31 to FR-34, FR-36
to FR-38. How it works and why without Microsoft or Google sign-in: app/services/calendar.py.
"""

from datetime import datetime, time

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Text,
    Time,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models._columns import str_enum, tz_datetime
from domain.types import Format


class CalendarSettings(Base):
    """One row per student who changed anything; without a row the defaults apply."""

    __tablename__ = "calendar_settings"

    # CASCADE: the row holds only the student's own settings and access data (FR-31).
    student_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    # Own feed: only the hash of the secret in the link, like login sessions.
    feed_token_hash: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    feed_created_at: Mapped[datetime | None] = tz_datetime(nullable=True)
    # FR-36: invitations by mail; may be turned off while the feed is on (else entries twice).
    invitations: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")

    # FR-31: the connected calendar, as the link of a published calendar (.ics). Secret: it shows
    # the student's busy times. Deleted with all busy times when they disconnect.
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_connected_at: Mapped[datetime | None] = tz_datetime(nullable=True)
    source_synced_at: Mapped[datetime | None] = tz_datetime(nullable=True)
    source_error: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # Package H: when the student was told that the calendar has not been read for 24 h. One mail
    # per failure: a new one only after a successful read (source_synced_at later than this).
    source_failing_mailed_at: Mapped[datetime | None] = tz_datetime(nullable=True)
    # FR-32, #32: how long reading this calendar took at worst lately, in seconds (jobs._sync_due):
    # the slow ones come after the quick ones in the tick. In the database, so a restart does not
    # make every calendar quick again.
    source_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)

    # FR-33: what the proposed slots look like.
    proposal_minutes: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    proposal_format: Mapped[Format | None] = mapped_column(
        str_enum(Format, "proposal_format"), nullable=True
    )


class BusyTime(Base):
    """FR-32: a busy time from the connected calendar, the next four weeks only. Nothing else of an
    event is stored: no title, no participants, no content."""

    __tablename__ = "busy_times"
    __table_args__ = (CheckConstraint("ends > starts", name="busy_time_positive"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    starts: Mapped[datetime] = tz_datetime()
    ends: Mapped[datetime] = tz_datetime()


class AvailabilityWindow(Base):
    """FR-33: a weekly window in Zurich time, e.g. Tuesdays 14:00 to 18:00."""

    __tablename__ = "availability_windows"
    __table_args__ = (
        CheckConstraint("weekday BETWEEN 0 AND 6", name="weekday_range"),  # 0 = Monday
        CheckConstraint("latest > earliest", name="window_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    weekday: Mapped[int] = mapped_column(Integer)
    earliest: Mapped[time] = mapped_column(Time)
    latest: Mapped[time] = mapped_column(Time)

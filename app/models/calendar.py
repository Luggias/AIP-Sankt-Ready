"""Calendar of a student (CS 1): own feed, invitations, connected calendars. FR-31 to FR-34, FR-36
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

    # FR-33: what the proposed slots look like.
    proposal_minutes: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    proposal_format: Mapped[Format | None] = mapped_column(
        str_enum(Format, "proposal_format"), nullable=True
    )


class CalendarSource(Base):
    """FR-31: a connected calendar, as the link of a published calendar (.ics). #50 (weekly of
    2.12.2026): up to three per student (MAX_SOURCES in app/api/calendar.py), e.g. one for the
    university and one for work. The link is secret: it shows the student's busy times and is
    never sent back to the browser. Removing it deletes its busy times (busy_times.source_id)."""

    __tablename__ = "calendar_sources"

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    url: Mapped[str] = mapped_column(Text)
    # Chosen by the student ("Uni", "Work"); without one the page shows the host of the link.
    name: Mapped[str | None] = mapped_column(String(40), nullable=True)
    connected_at: Mapped[datetime] = tz_datetime()
    synced_at: Mapped[datetime | None] = tz_datetime(nullable=True)  # the last successful read
    error: Mapped[str | None] = mapped_column(String(200), nullable=True)  # of the last read
    # Package H: when the student was told that this calendar has not been read for 24 h. One mail
    # per failure: a new one only after a successful read (synced_at later than this).
    failing_mailed_at: Mapped[datetime | None] = tz_datetime(nullable=True)
    # FR-32, #32: how long reading this calendar took at worst lately, in seconds (jobs._sync_due):
    # the slow ones come after the quick ones in the tick. In the database, so a restart does not
    # make every calendar quick again.
    seconds: Mapped[float | None] = mapped_column(Float, nullable=True)


class BusyTime(Base):
    """FR-32: a busy time from a connected calendar, the next four weeks only. Nothing else of an
    event is stored: no title, no participants, no content. The student is busy when any of their
    calendars says so (#50)."""

    __tablename__ = "busy_times"
    __table_args__ = (CheckConstraint("ends > starts", name="busy_time_positive"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    source_id: Mapped[int] = mapped_column(
        ForeignKey("calendar_sources.id", ondelete="CASCADE"), index=True
    )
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

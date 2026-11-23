"""Ratings and blacklist points: schema only, the logic belongs to CS 2 and BWL 3.
FR-13 to FR-16, FR-26 to FR-30, NFR-4."""

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    SmallInteger,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models._columns import str_enum, tz_datetime
from domain.types import Reason

SCORES = ("punctuality", "engagement", "preparation", "performance")


class Rating(Base):
    """Written once, never updated or deleted (NFR-4): the API offers no such route."""

    __tablename__ = "ratings"
    __table_args__ = (
        UniqueConstraint("booking_id", "rater_id", name="uq_ratings_booking_rater"),  # FR-14
        *(
            CheckConstraint(f"{s} IS NULL OR {s} BETWEEN 1 AND 5", name=f"{s}_range")
            for s in SCORES
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # RESTRICT everywhere: ratings outlive nothing they refer to (NFR-4, review of PR #2).
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id", ondelete="RESTRICT"))
    rater_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    rated_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    submitted_at: Mapped[datetime] = tz_datetime()
    no_show: Mapped[bool] = mapped_column(Boolean, default=False)  # FR-26
    punctuality: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    engagement: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    preparation: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    performance: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)  # FR-16
    feedback: Mapped[str] = mapped_column(Text, default="")  # FR-16


class Point(Base):
    """A blacklist point (FR-10, FR-26, FR-27)."""

    __tablename__ = "points"

    id: Mapped[int] = mapped_column(primary_key=True)
    # RESTRICT: deleting an account or booking must not wipe blacklist points (FR-27, FR-28).
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    reason: Mapped[Reason] = mapped_column(str_enum(Reason, "point_reason"))
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id", ondelete="RESTRICT"))
    at: Mapped[datetime] = tz_datetime()

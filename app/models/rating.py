"""Ratings and blacklist points: schema only, the logic belongs to CS 2 and BWL 3.
FR-13 to FR-16, FR-26 to FR-30, NFR-4. SuspensionNotice: package G, the mail when a suspension
ends (FR-27)."""

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models._columns import Json, str_enum, tz_datetime
from domain.types import Reason, Track

TRACK_VALUES = ", ".join(f"'{t.value}'" for t in Track)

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
        # FR-13: only a track of the profile (security review of FR-13, like the scores above)
        CheckConstraint(f"track IS NULL OR track IN ({TRACK_VALUES})", name="track_known"),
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
    # FR-16, #53: the mean of the feedback sheet with one decimal (performance_of); old ratings
    # have whole numbers. Read as a float: domain/ takes int or float, not Decimal.
    performance: Mapped[float | None] = mapped_column(Numeric(2, 1, asdecimal=False), nullable=True)
    feedback: Mapped[str] = mapped_column(Text, default="")  # FR-16
    # FR-13: the feedback sheet. The target track the rater chose (none for personal fit) and per
    # criterion {"score": 1-5, "comment": text}, each part optional (ratings_blacklist.SUB_FEEDBACK,
    # issue #36); private like performance (FR-16). Empty for a no-show.
    track: Mapped[str | None] = mapped_column(String(30), nullable=True)
    sub_feedback: Mapped[dict[str, dict]] = mapped_column(Json, default=dict, server_default="{}")


class Point(Base):
    """A blacklist point (FR-10, FR-26, FR-27)."""

    __tablename__ = "points"

    id: Mapped[int] = mapped_column(primary_key=True)
    # RESTRICT: deleting an account or booking must not wipe blacklist points (FR-27, FR-28).
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    reason: Mapped[Reason] = mapped_column(str_enum(Reason, "point_reason"))
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id", ondelete="RESTRICT"))
    at: Mapped[datetime] = tz_datetime()


class SuspensionNotice(Base):
    """FR-27: the mail «Your suspension has ended» goes once per suspension. A suspension is not
    stored (rules.suspensions computes it from the points), so the tick remembers here who it
    saw suspended and until when, and when it sent the mail (jobs.suspension_lifted)."""

    __tablename__ = "suspension_notices"

    # CASCADE: a notice is only bookkeeping for a mail, nothing to keep for a deleted account.
    student_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    until: Mapped[datetime] = tz_datetime()  # the end of the suspension last seen
    lifted_mail_at: Mapped[datetime | None] = tz_datetime(nullable=True)  # None: not sent yet
    # Failed tries of the mail and the last one (review of PR #28 by CS 1): it is tried again after
    # LIFTED_MAIL_RETRY_AFTER, at most MAX_LIFTED_MAIL_TRIES times (jobs.suspension_lifted).
    lifted_mail_tries: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    lifted_mail_tried_at: Mapped[datetime | None] = tz_datetime(nullable=True)

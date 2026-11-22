"""Student profile. FR-3, FR-3a, FR-3b."""

from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, SmallInteger, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, utcnow
from app.models._columns import Json, str_enum, tz_datetime
from domain.types import Gpa


class Profile(Base):
    __tablename__ = "profiles"
    __table_args__ = (
        CheckConstraint("semester BETWEEN 1 AND 20", name="semester_range"),
        CheckConstraint(
            "internships_tier1 >= 0 AND internships_tier2 >= 0 AND internships_tier3 >= 0",
            name="internships_non_negative",
        ),
    )

    student_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    name: Mapped[str] = mapped_column(String(120))
    major: Mapped[str] = mapped_column(String(120))
    semester: Mapped[int] = mapped_column(SmallInteger)
    # Lists of enum values from domain/types.py, e.g. ["consulting", "law"].
    tracks: Mapped[list[str]] = mapped_column(Json, default=list)
    formats: Mapped[list[str]] = mapped_column(Json, default=list)
    languages: Mapped[list[str]] = mapped_column(Json, default=list)
    gpa: Mapped[Gpa | None] = mapped_column(str_enum(Gpa, "gpa"), nullable=True)
    internships_tier1: Mapped[int] = mapped_column(SmallInteger, default=0)
    internships_tier2: Mapped[int] = mapped_column(SmallInteger, default=0)
    internships_tier3: Mapped[int] = mapped_column(SmallInteger, default=0)
    updated_at: Mapped[datetime] = tz_datetime(default=utcnow, onupdate=utcnow)

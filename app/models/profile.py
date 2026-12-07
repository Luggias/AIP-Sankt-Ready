"""Student profile. FR-3, FR-3a, FR-3b."""

from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, SmallInteger, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models._columns import Json, str_enum, updated_at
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
    programme: Mapped[str] = mapped_column(String(120))  # bachelor or master programme
    semester: Mapped[int] = mapped_column(SmallInteger)
    # Lists of enum values from domain/types.py, e.g. ["consulting", "law"].
    tracks: Mapped[list[str]] = mapped_column(Json, default=list)
    languages: Mapped[list[str]] = mapped_column(Json, default=list)
    gpa: Mapped[Gpa | None] = mapped_column(str_enum(Gpa, "gpa"), nullable=True)
    internships_tier1: Mapped[int] = mapped_column(SmallInteger, default=0)
    internships_tier2: Mapped[int] = mapped_column(SmallInteger, default=0)
    internships_tier3: Mapped[int] = mapped_column(SmallInteger, default=0)
    # FR-3b: firms of completed internships; the three tier counts above are derived from them
    # (domain.firms.count_tiers) and stored for filtering.
    internship_firms: Mapped[list[str]] = mapped_column(Json, default=list)
    # Optional: firms the student is preparing for, normalised by domain.firms.normalize_firms.
    target_firms: Mapped[list[str]] = mapped_column(Json, default=list)
    # #51: which track "Other" is, only with "Other" (schemas._ProfileFields), and the
    # LinkedIn link in its one form (services/linkedin.py). Both optional.
    other_track: Mapped[str | None] = mapped_column(String(40), nullable=True)
    linkedin_url: Mapped[str | None] = mapped_column(String(400), nullable=True)
    updated_at: Mapped[datetime] = updated_at()

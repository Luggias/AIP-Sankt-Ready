"""Student profile. FR-3, FR-3a, FR-3b."""

from datetime import date, datetime

from sqlalchemy import CheckConstraint, ForeignKey, SmallInteger, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, utcnow
from app.models._columns import Json, str_enum, updated_at
from domain import semester as hsg
from domain import universities
from domain.programmes import Level
from domain.types import Gpa
from domain.zones import ZURICH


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
    programme: Mapped[str] = mapped_column(String(120))  # suggested or typed (#120)
    level: Mapped[Level] = mapped_column(str_enum(Level, "level"), server_default="other")  # #120
    # #120: key of domain/universities.py, set from the address when the account is created and
    # never by the student; the name to show is ``university`` below. The two defaults are only for
    # the version before #120, which runs on while a new one starts (runbook): it knew the HSG only.
    university_key: Mapped[str] = mapped_column("university", String(40), server_default="unisg.ch")
    # The semester as the student entered it, and the HSG semester it was right in
    # (domain.semester); read and set it as ``semester`` below, which counts on by itself (#18).
    semester_entered: Mapped[int] = mapped_column("semester", SmallInteger)
    semester_term: Mapped[int] = mapped_column(SmallInteger)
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

    @property
    def university(self) -> str:
        return universities.name_of(self.university_key)

    @property
    def semester(self) -> int:
        """The semester today: one more each February and August since it was entered (proposal
        of CS 2 on #18). Everything that reads the profile gets this value: the API, the search
        card and the search through repositories.to_domain_profile."""
        return hsg.current(self.semester_entered, self.semester_term, _today())

    @semester.setter
    def semester(self, value: int) -> None:
        """A semester entered today is right as of today's HSG semester; so a profile saved
        again (also with a semester from a new CV) counts on from now."""
        self.semester_entered = value
        self.semester_term = hsg.term_of(_today())


def _today() -> date:
    """Today in St. Gallen, where the HSG semester changes."""
    return utcnow().astimezone(ZURICH).date()

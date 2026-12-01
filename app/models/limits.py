"""The daily budgets of app/services/rate_limit.py, counted in the database (review of PR #35 by
CS 2): with minReplicas 0 the container stops after a quiet phase, and counters in memory start
from zero again."""

from datetime import datetime

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models._columns import tz_datetime


class RateCount(Base):
    """How often a budget (``name``, e.g. "mails") was used in one hour of UTC."""

    __tablename__ = "rate_counts"

    name: Mapped[str] = mapped_column(String(40), primary_key=True)
    hour: Mapped[datetime] = tz_datetime(primary_key=True)
    n: Mapped[int] = mapped_column(Integer)

"""Database engine, session and declarative base."""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends
from sqlalchemy import MetaData, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

# Stable constraint names, so Alembic migrations stay reviewable.
NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


def utcnow() -> datetime:
    return datetime.now(UTC)


engine = create_engine(get_settings().database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def counting_sessions(url: str) -> sessionmaker:
    """Sessions for the daily budgets of rate_limit.py, on a pool of their own (second review of
    PR #35 by CS 2). A request counts a mail while it holds its own connection: from the pool of
    the requests (5 + 10), 16 requests at the same moment each waited for a 16th connection that
    never came free, for 30 s, and the whole app stood still. Counting takes a connection for a
    few milliseconds, one at a time under the advisory lock anyway, so 3 are enough; after 5 s of
    waiting the mail counts as refused."""
    counting = create_engine(url, pool_pre_ping=True, pool_size=3, max_overflow=0, pool_timeout=5)
    return sessionmaker(bind=counting, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request."""
    with SessionLocal() as session:
        yield session


# Use as parameter type in routes: ``def route(db: DbSession): ...``
DbSession = Annotated[Session, Depends(get_db)]

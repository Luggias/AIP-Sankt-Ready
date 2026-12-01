"""Database engine, session and declarative base."""

import inspect
import logging
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from functools import wraps
from typing import Annotated, Any

from fastapi import Depends
from fastapi.routing import APIRoute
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


def release(db: Session) -> None:
    """End the request's transaction and give its connection back to the pool, before a mail is
    counted or sent (third review of PR #35 by CS 2). Counting can wait up to 5 s for the pool of
    counting_sessions and its advisory lock, Brevo takes as long as it takes; a request that held
    its connection meanwhile, idle in transaction, left the other requests without one: 100 resets
    at the same moment took all 15, and the app stood still for 30 s. Nothing is pending here, so
    the commit writes nothing; the loaded rows stay usable (expire_on_commit=False), and the next
    query takes a connection again."""
    db.commit()


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request."""
    with SessionLocal() as session:
        yield session


# Use as parameter type in routes: ``def route(db: DbSession): ...``
DbSession = Annotated[Session, Depends(get_db)]


class ReleasingRoute(APIRoute):
    """The class of every route of the app (``APIRouter(route_class=ReleasingRoute)``, checked by
    tests/api/test_rate_limits.py): a route that is not async gives its connection back as soon
    as it returns (fourth review of PR #35 by CS 2).

    Such a route runs in one of the 40 threads of the thread pool, and FastAPI checks its answer
    afterwards in another one; the session of get_db only closes after that. Meanwhile it kept its
    connection, idle in transaction: with 100 requests at once (GET /api/health/db, or the pages
    of one account), the 15 routes with a connection waited for a thread to check their answer,
    the 40 threads waited for a connection, and the app stood still for 30 to 60 s, also before
    PR #35. A route that did not commit loses its changes, as it did when the session closed."""

    def __init__(self, path: str, endpoint: Callable[..., Any], **kwargs: Any) -> None:
        super().__init__(path, _released_after(endpoint), **kwargs)


log = logging.getLogger(__name__)


def _released_after(endpoint: Callable[..., Any]) -> Callable[..., Any]:
    if inspect.iscoroutinefunction(endpoint):
        return endpoint  # runs in the event loop; no async route takes a session

    @wraps(endpoint)
    def route(*args: Any, **kwargs: Any) -> Any:
        try:
            return endpoint(*args, **kwargs)
        finally:
            for value in kwargs.values():
                if isinstance(value, Session):
                    # A rollback that fails itself (connection gone) is logged and does not hide
                    # the route's own error (fifth review of PR #35 by CS 2); the session is
                    # closed after the answer as before (get_db).
                    try:
                        value.rollback()
                    except Exception:
                        log.exception("Giving the connection back after the route failed")

    return route

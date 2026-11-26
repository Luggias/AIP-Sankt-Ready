"""Login sessions and access control. FR-24, NFR-1.

NFR-1 is enforced in one place: ``require_login`` runs for **every** route of the app (it is a
global dependency in app/main.py). A route is reachable without login only if it is marked
with ``@public``. A new route is therefore protected by default, and making it public is a visible
change in the code (tests/api/test_access_control.py checks the exact list of public routes).

The decision uses the route's endpoint, not its path: with nested routers, FastAPI reports
the path without the router prefix, so comparing path strings is unreliable.
"""

from datetime import timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, select

from app.config import cookie_secure, get_settings
from app.db import DbSession, utcnow
from app.models import AuthSession, User
from app.services.security import hash_token, new_token

SESSION_COOKIE = "sr_session"


def public(endpoint):
    """Mark a route as reachable without login. Put it directly under the route decorator:

    @router.post("/auth/login")
    @public
    def login(...): ...
    """
    endpoint.__sankt_public__ = True
    return endpoint


def is_public(endpoint) -> bool:
    return getattr(endpoint, "__sankt_public__", False)


def _session_user(request: Request, db: DbSession) -> User | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    return db.scalar(
        select(User)
        .join(AuthSession, AuthSession.user_id == User.id)
        .where(AuthSession.token_hash == hash_token(token), AuthSession.expires_at > utcnow())
    )


OptionalUser = Annotated[User | None, Depends(_session_user)]


def require_login(request: Request, user: OptionalUser) -> None:
    """Global dependency: 401 for every non-public route without a valid session."""
    if is_public(request.scope.get("endpoint")):
        return
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Please log in.")


def current_user(user: OptionalUser) -> User:
    """For protected routes: the logged-in user (``require_login`` already ran)."""
    if user is None:  # only reachable if a protected route was wrongly marked @public
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Please log in.")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def start_session(db: DbSession, user: User) -> str:
    """Add a login session; returns the token for ``set_session_cookie``. Set the cookie only
    after the commit, so a failed commit never leaves a cookie without a session (review of
    package B)."""
    token, token_hash = new_token()
    lifetime = timedelta(days=get_settings().session_days)
    db.add(AuthSession(token_hash=token_hash, user_id=user.id, expires_at=utcnow() + lifetime))
    return token


def set_session_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.session_days * 24 * 60 * 60,
        httponly=True,  # JavaScript cannot read it (XSS)
        samesite="lax",  # not sent with cross-site POSTs (CSRF), together with the Origin check
        secure=cookie_secure(settings),
        path="/",
    )


def end_session(request: Request, db: DbSession, response: Response) -> None:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        db.execute(delete(AuthSession).where(AuthSession.token_hash == hash_token(token)))
    response.delete_cookie(SESSION_COOKIE, path="/")

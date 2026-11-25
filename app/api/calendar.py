"""The student's calendar (CS 1): own feed to subscribe to, invitations by mail (FR-36).

The feed link works without login, because calendar programs cannot log in. It holds a secret of
256 random bits; only its hash is stored, like login sessions. A new link replaces the old one,
so a link that got out can be stopped. How the calendar works overall: app/services/calendar.py.
"""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Response, status
from pydantic import BaseModel
from sqlalchemy import select

from app.auth import CurrentUser, public
from app.db import DbSession, utcnow
from app.models import CalendarSettings
from app.services import calendar
from app.services.security import hash_token, new_token

router = APIRouter(tags=["calendar"])


class CalendarOut(BaseModel):
    feed: bool  # an own feed link exists
    invitations: bool  # FR-36: invitations by mail
    feed_url: str | None = None  # only right after creating it; afterwards only the hash is known


class InvitationsIn(BaseModel):
    invitations: bool


def _settings(db, student_id: int) -> CalendarSettings:
    settings = calendar.settings_of(db, student_id)
    if settings is None:
        settings = CalendarSettings(student_id=student_id, invitations=True)
        db.add(settings)
    return settings


def _out(settings: CalendarSettings | None, feed_url: str | None = None) -> CalendarOut:
    feed = settings is not None and settings.feed_token_hash is not None
    return CalendarOut(
        feed=feed,
        invitations=not feed or settings.invitations,
        feed_url=feed_url,
    )


@router.get("/calendar")
def get_calendar(user: CurrentUser, db: DbSession) -> CalendarOut:
    return _out(calendar.settings_of(db, user.id))


@router.post("/calendar/feed")
def create_feed(user: CurrentUser, db: DbSession) -> CalendarOut:
    """A new feed link; an earlier one stops working."""
    token, token_hash = new_token()
    settings = _settings(db, user.id)
    settings.feed_token_hash = token_hash
    settings.feed_created_at = utcnow()
    db.commit()
    return _out(settings, f"{calendar.base_url()}/api/feed/{token}.ics")


@router.delete("/calendar/feed", status_code=status.HTTP_204_NO_CONTENT)
def delete_feed(user: CurrentUser, db: DbSession) -> None:
    """Stop the feed; invitations by mail come again, so no session is missing."""
    settings = calendar.settings_of(db, user.id)
    if settings is not None:
        settings.feed_token_hash = None
        settings.feed_created_at = None
        settings.invitations = True
        db.commit()


@router.put("/calendar/invitations")
def set_invitations(body: InvitationsIn, user: CurrentUser, db: DbSession) -> CalendarOut:
    settings = calendar.settings_of(db, user.id)
    if not body.invitations and (settings is None or settings.feed_token_hash is None):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Subscribe to your calendar feed first, then you can turn off the invitations.",
        )
    settings = _settings(db, user.id)
    settings.invitations = body.invitations
    db.commit()
    return _out(settings)


Token = Annotated[str, Path(pattern=r"^[A-Za-z0-9_-]{20,100}$")]


@router.get("/feed/{token}.ics")
@public
def feed(token: Token, db: DbSession) -> Response:
    """The own feed (METHOD:PUBLISH). Public: the secret in the link is the access."""
    settings = db.scalar(
        select(CalendarSettings).where(CalendarSettings.feed_token_hash == hash_token(token))
    )
    if settings is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Calendar not found.")
    body = calendar.feed(calendar.feed_entries(db, settings.student_id, utcnow()))
    return Response(
        body,
        media_type="text/calendar; charset=utf-8",
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": 'inline; filename="sankt-ready.ics"',
        },
    )

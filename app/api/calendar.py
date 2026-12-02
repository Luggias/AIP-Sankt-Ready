"""The student's calendar (CS 1): own feed to subscribe to, invitations by mail (FR-36), the
connected calendars with their busy times (up to three since #50) and the proposed slots (FR-31 to
FR-33).

The feed link works without login, because calendar programs cannot log in. It holds a secret of
256 random bits; only its hash is stored, like login sessions. A new link replaces the old one,
so a link that got out can be stopped. How the calendar works overall: app/services/calendar.py.
"""

import threading
from datetime import datetime, time, timedelta
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Path, Response, status
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.auth import CurrentUser, public
from app.db import DbSession, ReleasingRoute, release, utcnow
from app.models import (
    AvailabilityWindow,
    BookingStatus,
    BusyTime,
    CalendarSettings,
    CalendarSource,
    Slot,
)
from app.services import busy, calendar, ics_parse, rate_limit, session_mail
from app.services.email import (
    EmailSender,
    calendar_entry_mail,
    calendar_entry_removed_mail,
    get_email_sender,
)
from app.services.security import hash_token, new_token
from domain.types import DURATIONS, Format

router = APIRouter(tags=["calendar"], route_class=ReleasingRoute)
Mailer = Annotated[EmailSender, Depends(get_email_sender)]


class WindowIO(BaseModel):
    """FR-33: a weekly window in Zurich time, on the quarter hour."""

    weekday: int = Field(ge=0, le=6)  # 0 = Monday
    earliest: time
    latest: time

    @model_validator(mode="after")
    def _valid(self) -> "WindowIO":
        for value in (self.earliest, self.latest):
            if value.minute % 15 or value.second or value.microsecond:
                raise ValueError("Windows start and end on the quarter hour.")
        if self.latest <= self.earliest:
            raise ValueError("A window must end after it starts.")
        return self


MAX_SOURCES = 3  # #50, weekly of 2.12.2026


class SourceOut(BaseModel):
    """FR-31, FR-32: a connected calendar. The link itself is never sent back: it is secret."""

    id: int
    name: str | None  # chosen by the student; without one the page shows the host
    host: str  # of the link, so the student knows which calendar it is
    synced_at: datetime | None  # the last successful read
    error: str | None  # of the last read
    failing: bool  # not read for 24 h or more; the overview shows a note (idea of CS 2)


class CalendarOut(BaseModel):
    feed: bool  # an own feed link exists
    invitations: bool  # FR-36: invitations by mail
    feed_url: str | None = None  # only right after creating it; afterwards only the hash is known
    # FR-31, FR-32: the connected calendars (#50: up to MAX_SOURCES)
    sources: list[SourceOut] = []
    max_sources: int = MAX_SOURCES
    connected: bool = False  # at least one
    failing: bool = False  # one of them is failing
    # FR-33
    windows: list[WindowIO] = []
    minutes: int | None = None
    format: Format | None = None


class SourceIn(BaseModel):
    url: str = Field(max_length=2000)
    # #50: "Uni", "Work"; left out or empty, the page shows the host of the link
    name: str | None = Field(default=None, max_length=40)
    # FR-31: explicit consent to reading the busy times
    consent: bool

    @field_validator("name")
    @classmethod
    def _name(cls, value: str | None) -> str | None:
        value = (value or "").strip()
        if value and not value.isprintable():
            raise ValueError("The name cannot contain line breaks or control characters.")
        return value or None


class AvailabilityIn(BaseModel):
    windows: list[WindowIO] = Field(max_length=21)
    minutes: int
    format: Format

    @model_validator(mode="after")
    def _duration_fits_format(self) -> "AvailabilityIn":
        if self.minutes not in DURATIONS[self.format]:
            allowed = ", ".join(str(m) for m in DURATIONS[self.format])
            raise ValueError(f"This format takes {allowed} minutes.")
        return self


class ProposalOut(BaseModel):
    start: datetime
    duration_minutes: int
    format: Format


class InvitationsIn(BaseModel):
    invitations: bool


def _settings(db, student_id: int) -> CalendarSettings:
    """The student's settings, created on first use. Two requests at the same moment (a double
    click on "Create my calendar link") both found none; the second insert failed with a 500
    (review of PR #14 by CS 2). Now it takes the row the first one wrote."""
    settings = calendar.settings_of(db, student_id)
    if settings is not None:
        return settings
    try:
        with db.begin_nested():
            settings = CalendarSettings(student_id=student_id, invitations=True)
            db.add(settings)
    except IntegrityError:
        settings = db.get(CalendarSettings, student_id, populate_existing=True)
    return settings


def _out(db, student_id: int, feed_url: str | None = None) -> CalendarOut:
    settings = calendar.settings_of(db, student_id)
    feed = settings is not None and settings.feed_token_hash is not None
    windows = [WindowIO(**vars(w)) for w in busy.windows_of(db, student_id)]
    now = utcnow()
    sources = [
        SourceOut(
            id=source.id,
            name=source.name,
            host=urlsplit(source.url).hostname or "",
            synced_at=source.synced_at,
            error=source.error,
            failing=busy.failing(source, now),
        )
        for source in busy.sources_of(db, student_id)
    ]
    return CalendarOut(
        feed=feed,
        invitations=not feed or settings.invitations,
        feed_url=feed_url,
        sources=sources,
        connected=bool(sources),
        failing=any(source.failing for source in sources),
        windows=windows,
        minutes=settings.proposal_minutes if settings else None,
        format=settings.proposal_format if settings else None,
    )


@router.get("/calendar")
def get_calendar(user: CurrentUser, db: DbSession) -> CalendarOut:
    return _out(db, user.id)


@router.post("/calendar/feed")
def create_feed(user: CurrentUser, db: DbSession) -> CalendarOut:
    """A new feed link; an earlier one stops working."""
    token, token_hash = new_token()
    settings = _settings(db, user.id)
    settings.feed_token_hash = token_hash
    settings.feed_created_at = utcnow()
    db.commit()
    return _out(db, user.id, f"{calendar.base_url()}/api/feed/{token}.ics")


def _follow_setting(db, mailer: EmailSender, student_id: int, wanted_before: bool) -> None:
    """FR-36, FR-37: the calendar follows a change of the setting for the sessions already booked
    (review of PR #14 by CS 2, third round). Turned on: each upcoming session without an entry
    gets its invitation. Turned off: each entry from an invitation is removed, since the feed
    shows the session (otherwise it is in the calendar twice).

    One mail per session. Each booking is locked, checked to be still active and marked before
    its mail goes out, like a cancellation, so the two cannot overwrite each other (fourth
    round). The invitations count on the student's limit and calendar_resends_by_student, the
    removals on removal_mails_total and removal_mails_by_sender (session_mail.py). A mail that is
    not sent takes its mark back."""
    wanted = calendar.wants_invitations(db, student_id)
    if wanted == wanted_before:
        return
    to = calendar.email_of(db, student_id)
    ids = [booking.id for booking, _ in calendar.upcoming(db, student_id, utcnow())]
    for booking_id in ids:
        booking = calendar.locked_booking(db, booking_id)
        if (
            booking is None
            or booking.status != BookingStatus.ACTIVE
            or calendar.has_entry(booking, student_id) == wanted
        ):
            db.rollback()
            continue
        booking.calendar_sequence += 1  # above the last version the calendar has, also a CANCEL
        sequence = booking.calendar_sequence
        calendar.set_entry(booking, student_id, wanted)
        db.commit()
        slot = db.get(Slot, booking.slot_id)
        item = calendar.entry(db, booking, slot, student_id)
        if wanted:
            mail = calendar_entry_mail(to, item.partner, slot.start, calendar.invitation(item, to))
        else:
            removal = calendar.cancellation(item, to)
            mail = calendar_entry_removed_mail(to, item.partner, slot.start, removal)
        release(db)  # nothing held while it is counted and sent (db.release)
        sent = session_mail.send(
            mailer,
            mail,
            sender=student_id,
            kind="resend",
            booking_id=booking_id,
            own=True,
            removal=not wanted,
            entry=wanted,
        )
        if not sent:
            calendar.release_entry(db, booking_id, student_id, sequence, value=not wanted)


@router.delete("/calendar/feed", status_code=status.HTTP_204_NO_CONTENT)
def delete_feed(user: CurrentUser, db: DbSession, mailer: Mailer) -> None:
    """Stop the feed; invitations by mail come again, also for the sessions already booked, so
    no session is missing in the calendar."""
    settings = calendar.settings_of(db, user.id)
    if settings is not None:
        before = calendar.wants_invitations(db, user.id)
        settings.feed_token_hash = None
        settings.feed_created_at = None
        settings.invitations = True
        db.commit()
        _follow_setting(db, mailer, user.id, before)


@router.put("/calendar/invitations")
def set_invitations(
    body: InvitationsIn, user: CurrentUser, db: DbSession, mailer: Mailer
) -> CalendarOut:
    settings = calendar.settings_of(db, user.id)
    if not body.invitations and (settings is None or settings.feed_token_hash is None):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Subscribe to your calendar feed first, then you can turn off the invitations.",
        )
    before = calendar.wants_invitations(db, user.id)
    settings = _settings(db, user.id)
    settings.invitations = body.invitations
    db.commit()
    _follow_setting(db, mailer, user.id, before)
    return _out(db, user.id)


@router.post("/calendar/sources", status_code=status.HTTP_201_CREATED)
def connect(body: SourceIn, user: CurrentUser, db: DbSession) -> CalendarOut:
    """FR-31: connect a calendar by the link of a published calendar, up to MAX_SOURCES (#50). It
    is read right away; a link that cannot be read is not stored."""
    if not body.consent:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Agree that Sankt Ready reads your busy times first.",
        )
    student_id = user.id
    url = busy.normalise_url(body.url)
    _check_room(busy.sources_of(db, student_id), url)  # before the link is read: no try lost
    # One try per student at a time: tries sent together would each hold a thread of the API
    # for up to 30 seconds (fifth round). Not counted as a try.
    with _CONNECTING_LOCK:
        if student_id in _CONNECTING:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, STILL_READING)
        _CONNECTING.add(student_id)
    try:
        times = _read(db, student_id, body.url)
    finally:
        with _CONNECTING_LOCK:
            _CONNECTING.discard(student_id)
    _settings(db, student_id)
    # Counted again under the lock of the student's settings: two connects at the same moment
    # (two replicas during a new revision) cannot make a fourth.
    db.scalar(
        select(CalendarSettings)
        .where(CalendarSettings.student_id == student_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    _check_room(busy.sources_of(db, student_id), url)
    now = utcnow()
    # seconds None: a new link has not been read by the tick yet, so it counts as slow until it
    # has (jobs.py, review of PR #35 by CS 2). The read above does not count: whoever connects
    # knows when it comes.
    source = CalendarSource(student_id=student_id, url=url, name=body.name, connected_at=now)
    db.add(source)
    db.flush()
    busy.store(db, source, times, now)
    return _out(db, student_id)


def _check_room(sources: list[CalendarSource], url: str) -> None:
    """#50: at most MAX_SOURCES calendars, each once."""
    if any(source.url == url for source in sources):
        raise HTTPException(status.HTTP_409_CONFLICT, "This calendar is already connected.")
    if len(sources) >= MAX_SOURCES:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"You can connect up to {MAX_SOURCES} calendars. Remove one first.",
        )


_CONNECTING: set[int] = set()
_CONNECTING_LOCK = threading.Lock()
STILL_READING = "Your calendar is still being read. Wait a moment."
BUSY = "Too many calendars are being read right now. Try again in a minute."


def _read(db, student_id: int, link: str) -> list[busy.Interval]:
    """Fetch and read the calendar for ``connect``."""
    # Checked and counted in one step: tries sent at the same time would otherwise all pass the
    # check and each make the server fetch a link (review of PR #14 by CS 2). Every try counts,
    # also failed ones.
    if not rate_limit.calendar_connects_by_student.try_hit(str(student_id)):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many tries to connect a calendar. Try again in an hour.",
        )
    now = utcnow()
    # No transaction and no connection from the pool stays open while the link is read, up to
    # 45 seconds (review of PR #14 by CS 2, fourth round); the tick does the same (busy.sync).
    db.commit()
    try:
        # The process for the pages taken: no fetch at all, so nothing is loaded for nothing
        # (seventh round). Only a hint: it may be taken again by the time the fetch is done.
        if not ics_parse.slot_free("page"):
            raise busy.FetchBusy(BUSY)
        ics = busy.fetch(busy.normalise_url(link))
    except busy.FetchBusy:  # nothing was loaded: the try does not count (sixth round)
        rate_limit.calendar_connects_by_student.undo(str(student_id))
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, BUSY) from None
    except busy.SourceError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from None
    try:
        # Loaded: wait for the process as long as it can take, not 1 s (eighth round: three
        # fetches at once, one process, two lost their try). #32: as long as the other fetches
        # of the pages can take it in turn, else the third of three lost its try after 12 s.
        wait = (busy.PAGE_FETCHES - 1) * (ics_parse.HARD_SECONDS + 1)
        return busy.parse_busy(ics, now, now + busy.HORIZON, wait=wait)
    except busy.Busy:  # loaded, but no process free after all: the try counts (seventh round),
        # otherwise an account could make the server load links without end
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, BUSY) from None
    except busy.SourceError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from None


@router.delete("/calendar/sources/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
def disconnect(source_id: int, user: CurrentUser, db: DbSession) -> None:
    """FR-31: remove a calendar; its link and its busy times are deleted, those of the other
    calendars stay (#50). The windows stay: they are the student's own input, not calendar data.

    The row is locked first, like the tick does (busy.sync), so a removal while the tick saves
    this calendar waits for it instead of a deadlock (review of PR #14 by CS 2)."""
    source = db.scalar(
        select(CalendarSource)
        .where(CalendarSource.id == source_id, CalendarSource.student_id == user.id)
        .with_for_update()
    )
    if source is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Calendar not found.")
    db.execute(delete(BusyTime).where(BusyTime.source_id == source_id))
    db.delete(source)
    db.commit()


@router.put("/calendar/availability")
def set_availability(body: AvailabilityIn, user: CurrentUser, db: DbSession) -> CalendarOut:
    """FR-33: weekly windows and what a proposed slot looks like."""
    settings = _settings(db, user.id)
    settings.proposal_minutes = body.minutes
    settings.proposal_format = body.format
    db.execute(delete(AvailabilityWindow).where(AvailabilityWindow.student_id == user.id))
    db.add_all(AvailabilityWindow(student_id=user.id, **w.model_dump()) for w in body.windows)
    db.commit()
    return _out(db, user.id)


@router.get("/calendar/proposals")
def proposals(user: CurrentUser, db: DbSession) -> list[ProposalOut]:
    """FR-33: free times inside the windows that do not overlap the calendar, the student's own
    slots or their sessions. The student picks which to publish (POST /api/slots)."""
    settings = calendar.settings_of(db, user.id)
    if settings is None or not busy.sources_of(db, user.id):
        raise HTTPException(status.HTTP_409_CONFLICT, "Connect your calendar first.")
    if not settings.proposal_minutes or not settings.proposal_format:
        return []
    now = utcnow()
    end = now + busy.HORIZON + timedelta(days=1)
    blocked = (
        busy.busy_of(db, user.id, now, end)
        + busy.own_slots(db, user.id, now, end)
        + busy.own_sessions(db, user.id, now, end)
    )
    starts = busy.proposals(
        busy.windows_of(db, user.id),
        settings.proposal_minutes,
        now,
        blocked,
        until=now + busy.HORIZON,  # the busy times are known only until then
    )
    return [
        ProposalOut(
            start=s, duration_minutes=settings.proposal_minutes, format=settings.proposal_format
        )
        for s in starts
    ]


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

"""The student's calendar (CS 1): own feed to subscribe to, invitations by mail (FR-36), the
connected calendars with their busy times (up to three since #50) and the proposed slots (FR-31 to
FR-33).

The feed link works without login, because calendar programs cannot log in. It holds a secret of
256 random bits; only its hash is stored, like login sessions. A new link replaces the old one,
so a link that got out can be stopped. How the calendar works overall: app/services/calendar.py.
"""

import logging
import threading
import unicodedata
from datetime import datetime, time, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Request, Response, status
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
from app.services import busy, calendar, ics_parse, names, rate_limit, replies, session_mail
from app.services.email import (
    EmailSender,
    calendar_entry_mail,
    calendar_entry_removed_mail,
    get_email_sender,
)
from app.services.security import hash_token, new_token
from domain.types import DURATIONS, Format

log = logging.getLogger(__name__)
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


NAME_LENGTH = 40
# Format characters that stay in a name: the joiners in emoji made of several (a woman and a
# laptop make a technologist) and in some scripts.
JOINERS = {"\u200c", "\u200d"}
REFUSED = {"Cc", "Cf", "Cs", "Zl", "Zp"}  # control, format, surrogate, line and paragraph breaks
# Re-review of #60 by CS 2: characters that show nothing. Refused: the Hangul fillers, the
# grapheme joiner and the like (the Default_Ignorable letters names.py refuses in a person's
# name) and the Braille blank. The variation selectors are among those letters, but emoji need
# them (a red heart), like the joiners: these stay, count as nothing to see and are left out when
# two names are compared, so "Uni" with a joiner at the end is "Uni".
_SELECTORS = {*range(0xFE00, 0xFE10), *range(0xE0100, 0xE01F0)}
BLANK = {chr(c) for c in names._INVISIBLE - _SELECTORS} | {"\u2800"}
UNSEEN = JOINERS | {chr(c) for c in _SELECTORS}


def clean_name(value: str | None) -> str | None:
    """#50: the name of a calendar, one short line; empty is None (the page shows the host).
    Review of #60 by CS 2: isprintable() refused the protected space (Option+Space on the Mac)
    and emoji, and 40 characters were counted before the strip. Now line breaks, control and
    format characters are refused (bidirectional overrides among them), every space counts as one
    space, and the length is counted after that. Re-review: a pasted tab is a space too, and a
    name needs something to see (BLANK, UNSEEN)."""
    value = unicodedata.normalize("NFC", value or "")
    if any(unicodedata.category(c) in REFUSED and c not in JOINERS | {"\t"} for c in value):
        raise ValueError("The name cannot contain line breaks or control characters.")
    if any(c in BLANK for c in value):
        raise ValueError("The name cannot contain characters that show nothing.")
    name = " ".join(value.split())
    if len(name) > NAME_LENGTH:
        raise ValueError(f"The name can have up to {NAME_LENGTH} characters.")
    if name and not name_key(name).strip():
        raise ValueError("The name needs a letter, digit or sign that can be seen.")
    return name or None


def name_key(name: str) -> str:
    """How two names of calendars are compared: in any case and without the characters that show
    nothing but stay in a name (UNSEEN)."""
    return "".join(c for c in name if c not in UNSEEN).casefold()


class SourceNameIn(BaseModel):
    """#50: "Uni", "Work"; null or empty, the page shows the host of the link. Also alone, to
    rename a calendar without connecting it again (review of #60 by CS 2); then the name must be
    given, since a PATCH with {} cleared it (re-review of #60 by CS 2)."""

    # The length is checked by clean_name, after the spaces; this only bounds what is read.
    name: str | None = Field(max_length=400)

    @field_validator("name")
    @classmethod
    def _name(cls, value: str | None) -> str | None:
        return clean_name(value)


class SourceIn(SourceNameIn):
    name: str | None = Field(default=None, max_length=400)  # optional when connecting
    url: str = Field(max_length=2000)
    # FR-31: explicit consent to reading the busy times
    consent: bool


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


class IntervalOut(BaseModel):
    start: datetime
    end: datetime


class WeekOut(BaseModel):
    """What Sankt Ready reads from the student's calendars (feedback of Lukas, 8.12.2026): the
    seven days from today, midnight in Zurich, as times only (FR-32 stores nothing else)."""

    start: datetime
    end: datetime
    # over all calendars, merged; the entries of the own sessions left out (FR-38)
    busy: list[IntervalOut]
    sessions: list[IntervalOut]  # the student's active sessions, as booker or as owner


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
            host=busy.host_of(source.url),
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
    _check_room(busy.sources_of(db, student_id), url, body.name)  # before the read: no try lost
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
    # Checked again under the lock of the student's settings: two connects at the same moment
    # (two replicas during a new revision) cannot make a fourth, the same link twice or the same
    # name twice.
    _lock_settings(db, student_id)
    _check_room(busy.sources_of(db, student_id), url, body.name)
    now = utcnow()
    # seconds None: a new link has not been read by the tick yet, so it counts as slow until it
    # has (jobs.py, review of PR #35 by CS 2). The read above does not count: whoever connects
    # knows when it comes.
    source = CalendarSource(student_id=student_id, url=url, name=body.name, connected_at=now)
    db.add(source)
    db.flush()
    busy.store(db, source, times, now)
    return _out(db, student_id)


def _lock_settings(db, student_id: int) -> None:
    """The student's settings, created if needed and locked until the commit: connects and
    renames of one student's calendars wait for each other."""
    _settings(db, student_id)
    db.scalar(
        select(CalendarSettings)
        .where(CalendarSettings.student_id == student_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def _check_room(sources: list[CalendarSource], url: str, name: str | None) -> None:
    """#50: at most MAX_SOURCES calendars, each once and each with its own name. ``url`` in the
    form of busy.normalise_url; the stored links are compared in that form too, since a link
    stored before the review of #60 may differ in case."""
    if any(busy.normalise_url(source.url) == url for source in sources):
        raise HTTPException(status.HTTP_409_CONFLICT, "This calendar is already connected.")
    if len(sources) >= MAX_SOURCES:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"You can connect up to {MAX_SOURCES} calendars. Remove one first.",
        )
    _check_name(sources, name, url)


def _check_name(others: list[CalendarSource], name: str | None, url: str) -> None:
    """Review of #60 by CS 2: two calendars without a name from the same provider (the HSG
    Outlook and a private one) both showed as outlook.office365.com. Each calendar is shown by
    a name of its own, the student's or the host of its link, whatever the case and the characters
    that show nothing (name_key, re-review of #60 by CS 2)."""
    label = name_key(busy.label(name, url))
    if not any(name_key(busy.label(other.name, other.url)) == label for other in others):
        return
    if name:
        detail = f"You already have a calendar called {name}. Choose another name."
    else:
        detail = (
            f"You already have a calendar from {busy.host_of(url)}. Give this one a name, "
            "for example Uni or Work."
        )
    raise HTTPException(status.HTTP_409_CONFLICT, detail)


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


@router.patch("/calendar/sources/{source_id}")
def rename(source_id: int, body: SourceNameIn, user: CurrentUser, db: DbSession) -> CalendarOut:
    """#50, review of #60 by CS 2: a calendar gets a new name, or none (then the host of its
    link), without removing and connecting it again. Under the lock of connect, so the names
    stay distinct also when both happen at the same moment.

    Re-review of #60 by CS 2: the row is locked too, as disconnect locks it. A removal in another
    tab between the select and the commit gave a StaleDataError (500); now it waits for the
    rename, or comes first and the rename answers 404. Settings before the row: disconnect and
    the tick lock rows only, never the settings, so no two wait for each other."""
    _lock_settings(db, user.id)
    source = db.scalar(
        select(CalendarSource)
        .where(CalendarSource.id == source_id, CalendarSource.student_id == user.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if source is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Calendar not found.")
    others = [s for s in busy.sources_of(db, user.id) if s.id != source_id]
    _check_name(others, body.name, source.url)
    source.name = body.name
    db.commit()
    return _out(db, user.id)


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


def _merged(intervals: list[busy.Interval]) -> list[busy.Interval]:
    """Overlapping or touching busy times as one: two calendars often hold the same lecture."""
    merged: list[busy.Interval] = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


@router.get("/calendar/week")
def week(user: CurrentUser, db: DbSession) -> WeekOut:
    """The week view of the calendar page: the busy times read and the own sessions, so the
    student sees whether the calendar was read right. Only the student's own data."""
    today = utcnow().astimezone(busy.ZURICH).date()
    start = datetime.combine(today, time(), tzinfo=busy.ZURICH)
    end = datetime.combine(today + timedelta(days=7), time(), tzinfo=busy.ZURICH)  # DST-proof
    sessions = [i for i in busy.own_sessions(db, user.id, start, end) if i[1] > start]
    taken = _merged(busy.busy_of(db, user.id, start, end))
    return WeekOut(
        start=start,
        end=end,
        busy=[IntervalOut(start=s, end=e) for s, e in taken],
        sessions=[IntervalOut(start=s, end=e) for s, e in sorted(sessions)],
    )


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


WORTH_SEEING = ("declined", "over the limit", "too large", "headers too", "too many", "blanks")


async def _reply_body(request: Request) -> bytes | str:
    """The body of a webhook call, or why it is not read: over the calls an hour of its IP or of
    all (rate_limit.calendar_replies_by_ip, calendar_replies; counted before reading, the one
    refusing counts neither), or over replies.MAX_BODY."""
    if not rate_limit.try_hit_all(
        (rate_limit.calendar_replies_by_ip, rate_limit.client_ip(request)),
        (rate_limit.calendar_replies, "all"),
    ):
        if rate_limit.calendar_replies.blocked("all"):
            return "over the limit of all calls"
        return "over the limit of its IP"
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > replies.MAX_BODY:
        return "too large"
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > replies.MAX_BODY:
            return "too large"
    return bytes(body)


@router.post("/calendar/replies")
@public
def calendar_reply(
    body: Annotated[bytes | str, Depends(_reply_body)], db: DbSession, mailer: Mailer
) -> dict[str, str]:
    """#66: Forward Email posts every mail to noreply@ here (webhook, runbook), above all the
    answers to calendar invitations. Public: the URL stands in the TXT record of the domain, so
    the reply itself must prove where it comes from (app/services/replies.py). Always 200, also
    when the call is dropped or fails, otherwise Forward Email defers the mail and the sender's
    server bounces it after days (#46); the answer says nothing about what became of it."""
    if isinstance(body, str):
        outcome = body
    else:
        try:
            outcome = replies.handle(db, mailer, body, utcnow())
        except Exception as error:
            db.rollback()
            # NFR-5: only the type; a traceback of reading a mail may quote its headers (review of
            # #67 by Luggias)
            log.error("Reading a calendar reply failed: %s", type(error).__name__)
            outcome = "failed"
    # only the outcome, nothing of the reply (NFR-5); worth seeing: a decline (rare), and a limit
    # that may have dropped a real one. Forward Email posts from a few IPs, so a flood by mail
    # fills the limit of its IP, not the one of all (review of #67).
    level = logging.WARNING if outcome.startswith(WORTH_SEEING) else logging.INFO
    log.log(level, "Calendar reply: %s", outcome)
    return {}

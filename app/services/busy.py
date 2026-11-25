"""The connected calendar (CS 1): busy times, proposed slots, warnings. FR-31 to FR-34, FR-38.

A student connects their calendar by pasting the link of a published calendar (.ics): in Outlook
"Publish a calendar" with "Can view when I'm busy", in Google the "secret address in iCal format",
in iCloud a public calendar. No sign-in with Microsoft or Google: the HSG tenant does not let
students grant calendar rights to third-party apps (calendar spike, docs/plan-cs1.md).

- FR-32: the tick job reads the link every 10 minutes and stores only the start and end of busy
  times in the next four weeks. Titles, participants and contents are read by the parser but never
  stored or logged; Outlook's "busy only" link does not even contain them.
- FR-38: busy times that match one of the student's own sessions exactly (the invitation they
  accepted) do not count.
- FR-33: weekly windows and a duration give proposed slots that fit the calendar.
- FR-34: a free published slot that clashes with a busy time gets a quiet note on "My slots"
  (no mail: CS 1, 25.11.2026).

The server fetches a link the student typed, so the fetch is fenced (server-side request forgery):
only https on port 443, every address the host resolves to must be public, also after a
redirect, at most 3 redirects, 10 seconds and 5 MB.
"""

import ipaddress
import logging
import socket
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo

import httpx
import recurring_ical_events
from icalendar import Calendar
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.models import AvailabilityWindow, Booking, BookingStatus, BusyTime, CalendarSettings, Slot

log = logging.getLogger(__name__)

ZURICH = ZoneInfo("Europe/Zurich")
HORIZON = timedelta(days=28)  # FR-32: the next four weeks
MAX_BYTES = 5 * 1024 * 1024
MAX_REDIRECTS = 3
MAX_BUSY = 2000  # per student; a calendar with more in four weeks is cut off
MAX_PROPOSALS = 60
QUARTER = timedelta(minutes=15)

Interval = tuple[datetime, datetime]


class SourceError(Exception):
    """A message for the student why the link cannot be used."""


def normalise_url(url: str) -> str:
    """webcal:// is https:// for our purpose (Apple and Outlook show links that way)."""
    url = url.strip()
    if url.lower().startswith("webcal://"):
        url = "https://" + url[len("webcal://") :]
    return url


def _check_host(url: str) -> None:
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        raise SourceError("Paste the link of your published calendar, starting with https://.")
    if parts.port not in (None, 443) or parts.username or parts.password:
        raise SourceError("This calendar link cannot be read.")
    try:
        infos = socket.getaddrinfo(parts.hostname, 443, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):  # UnicodeError: a host label over 63 characters (review)
        raise SourceError("The calendar server was not found. Check the link.") from None
    addresses = {ipaddress.ip_address(info[4][0]) for info in infos}
    if not addresses or not all(a.is_global for a in addresses):
        raise SourceError("This calendar link cannot be read.")


def fetch(url: str) -> bytes:
    """GET the published calendar, within the fence described above. Every failure becomes a
    SourceError with a message for the student, never a 500 (review of the calendar)."""
    try:
        return _fetch(url)
    except SourceError:
        raise
    except Exception:  # e.g. httpx.InvalidURL, which is no httpx.HTTPError
        log.warning("Reading a calendar link failed", exc_info=True)
        raise SourceError("This calendar link cannot be read. Check the link.") from None


def _fetch(url: str) -> bytes:
    for _ in range(MAX_REDIRECTS + 1):
        _check_host(url)
        try:
            with httpx.stream(
                "GET",
                url,
                timeout=10,
                follow_redirects=False,
                headers={"User-Agent": "SanktReady-Calendar/1.0", "Accept": "text/calendar"},
            ) as response:
                if response.is_redirect:
                    url = urljoin(url, response.headers.get("location", ""))
                    continue
                if response.status_code != 200:
                    raise SourceError(
                        f"The calendar server answered {response.status_code}. Is the calendar "
                        "still published?"
                    )
                body = bytearray()  # grows in place, no copy per chunk (review)
                for chunk in response.iter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        raise SourceError("This calendar is too large to read (over 5 MB).")
                return bytes(body)
        except httpx.HTTPError:
            raise SourceError("The calendar could not be loaded. Try again later.") from None
    raise SourceError("The calendar link redirects too often.")


def _aware(value: date | datetime) -> datetime:
    """All-day dates and floating times are read in Zurich time, then turned into UTC."""
    if not isinstance(value, datetime):
        value = datetime.combine(value, time(0))
    if value.tzinfo is None:
        value = value.replace(tzinfo=ZURICH)
    return value.astimezone(UTC)


def _is_free(event) -> bool:
    if str(event.get("TRANSP", "OPAQUE")).upper() == "TRANSPARENT":
        return True
    if str(event.get("STATUS", "")).upper() == "CANCELLED":
        return True
    status = str(event.get("X-MICROSOFT-CDO-BUSYSTATUS", "")).upper()
    return status in {"FREE", "WORKINGELSEWHERE"}


def parse_busy(ics: bytes, start: datetime, end: datetime) -> list[Interval]:
    """FR-32: only the busy intervals between ``start`` and ``end``, recurring events expanded."""
    try:
        calendar = Calendar.from_ical(ics)
        events = recurring_ical_events.of(calendar).between(start, end)
    except Exception:  # the library raises many kinds of errors for broken files
        raise SourceError("This link does not lead to a calendar (.ics).") from None
    busy = []
    for event in events:
        if _is_free(event) or "DTSTART" not in event:
            continue
        begins = event.decoded("DTSTART")
        if "DTEND" in event:
            ends = event.decoded("DTEND")
        elif "DURATION" in event:
            ends = begins + event.decoded("DURATION")
        else:  # RFC 5545: a date lasts one day, a date-time no time at all
            ends = begins if isinstance(begins, datetime) else begins + timedelta(days=1)
        begins, ends = max(_aware(begins), start), min(_aware(ends), end)
        if ends > begins:
            busy.append((begins, ends))
    return sorted(busy)[:MAX_BUSY]


def sync(db: Session, settings: CalendarSettings, now: datetime) -> None:
    """Read the connected calendar again and replace the stored busy times. A failure keeps the
    old busy times and records the reason, which the calendar page shows."""
    try:
        busy = parse_busy(fetch(settings.source_url), now, now + HORIZON)
    except SourceError as error:
        settings.source_error = str(error)[:200]
        db.commit()
        return
    store(db, settings, busy, now)


def store(db: Session, settings: CalendarSettings, busy: list[Interval], now: datetime) -> None:
    """Replace the student's busy times with ``busy``."""
    db.execute(delete(BusyTime).where(BusyTime.student_id == settings.student_id))
    db.add_all(BusyTime(student_id=settings.student_id, starts=s, ends=e) for s, e in busy)
    settings.source_synced_at = now
    settings.source_error = None
    db.commit()


def own_sessions(db: Session, student_id: int, start: datetime, end: datetime) -> list[Interval]:
    """The student's active sessions, as booker or as owner of the slot."""
    rows = db.execute(
        select(Slot.start, Slot.duration_minutes)
        .join(Booking, Booking.slot_id == Slot.id)
        .where(
            Booking.status == BookingStatus.ACTIVE,
            or_(Booking.booker_id == student_id, Slot.owner_id == student_id),
            Slot.start < end,
            Slot.start > start - timedelta(hours=3),
        )
    ).all()
    return [(s, s + timedelta(minutes=m)) for s, m in rows]


def busy_of(db: Session, student_id: int, start: datetime, end: datetime) -> list[Interval]:
    """FR-38: busy times without the ones that are exactly one of the student's own sessions
    (the entry of our invitation in their calendar)."""
    sessions = set(own_sessions(db, student_id, start, end))
    rows = db.execute(
        select(BusyTime.starts, BusyTime.ends).where(
            BusyTime.student_id == student_id, BusyTime.starts < end, BusyTime.ends > start
        )
    ).all()
    return [(s, e) for s, e in rows if (s, e) not in sessions]


def _overlaps(start: datetime, end: datetime, intervals: list[Interval]) -> bool:
    return any(s < end and start < e for s, e in intervals)


@dataclass(frozen=True)
class Window:
    weekday: int  # 0 = Monday
    earliest: time  # Zurich time
    latest: time


def proposals(
    windows: list[Window],
    minutes: int,
    now: datetime,
    blocked: list[Interval],
    days: int = HORIZON.days,
) -> list[datetime]:
    """FR-33: slot starts inside the windows of the next ``days`` days, one after the other
    (14:00, 15:00, ... for 60 minutes), on the quarter hour, in the future, and not overlapping
    anything in ``blocked`` (busy times, own slots, own sessions). After a conflict the next
    quarter hour is tried, so a gap after a busy time is used."""
    length = timedelta(minutes=minutes)
    today = now.astimezone(ZURICH).date()
    found: list[datetime] = []
    for offset in range(days + 1):
        day = today + timedelta(days=offset)
        for window in (w for w in windows if w.weekday == day.weekday()):
            # Zurich wall time; zoneinfo handles the changes to and from summer time.
            start = datetime.combine(day, window.earliest, ZURICH)
            latest = datetime.combine(day, window.latest, ZURICH)
            minute = start.minute + (-start.minute % 15)
            start = start.replace(minute=0) + timedelta(minutes=minute)
            while start + length <= latest:
                utc_start = start.astimezone(UTC)
                if utc_start <= now or _overlaps(utc_start, utc_start + length, blocked):
                    start += QUARTER  # try the next quarter hour, so no gap is missed
                    continue
                found.append(utc_start)
                if len(found) >= MAX_PROPOSALS:
                    return found
                start += length
    return sorted(found)


def windows_of(db: Session, student_id: int) -> list[Window]:
    rows = db.scalars(
        select(AvailabilityWindow)
        .where(AvailabilityWindow.student_id == student_id)
        .order_by(AvailabilityWindow.weekday, AvailabilityWindow.earliest)
    )
    return [Window(w.weekday, w.earliest, w.latest) for w in rows]


def own_slots(db: Session, student_id: int, start: datetime, end: datetime) -> list[Interval]:
    rows = db.execute(
        select(Slot.start, Slot.duration_minutes).where(
            Slot.owner_id == student_id,
            Slot.deleted_at.is_(None),
            Slot.start < end,
            Slot.start > start - timedelta(hours=3),
        )
    ).all()
    return [(s, s + timedelta(minutes=m)) for s, m in rows]


def clashing_free_slots(db: Session, student_id: int, now: datetime) -> list[Slot]:
    """FR-34: the student's free published slots that overlap a busy time of their calendar."""
    booked = select(Booking.slot_id).where(Booking.status == BookingStatus.ACTIVE)
    slots = db.scalars(
        select(Slot).where(
            Slot.owner_id == student_id,
            Slot.deleted_at.is_(None),
            Slot.start > now,
            Slot.id.not_in(booked),
        )
    ).all()
    if not slots:
        return []
    busy = busy_of(db, student_id, now, now + HORIZON + timedelta(days=90))
    return [
        s
        for s in slots
        if _overlaps(s.start, s.start + timedelta(minutes=s.duration_minutes), busy)
    ]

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
redirect, at most 3 redirects, 20 seconds in all and 5 MB. The connection goes to the address
that was checked, with the host name only for TLS and the Host header, so a DNS server that
answers differently the second time cannot redirect it into the own network (DNS rebinding,
review of PR #14 by CS 2).

Reading the file is fenced as well (review of PR #14 by CS 2, three rounds): rules repeating every
second or minute are refused, and so is a calendar whose rules would repeat more than
MAX_OCCURRENCES times from their start (estimated from the rule, before anything is expanded: the
library computes every repetition from DTSTART on, so a yearly or hourly event starting in year 1
took seconds before the first one came out). This holds for the rules of events and of the time
zones a calendar defines (VTIMEZONE), which are expanded when a time is converted. Recurring events
are then expanded one by one in time order, and reading stops after MAX_BUSY busy times, MAX_EVENTS
events or 5 seconds.

The library keeps the time zones a calendar defines in one cache for the whole process, under their
name, and keeps the first one it saw: a calendar could change the times of every later calendar
that uses the same name (often a Windows name like "W. Europe Standard Time"), or leave a time zone
with a rule that is expensive to expand. Each calendar is therefore read alone, with an empty cache,
which is emptied again afterwards.
"""

import ipaddress
import logging
import socket
import threading
import time as clock
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo

import httpx
import recurring_ical_events
from icalendar import Calendar
from icalendar.timezone import tzp
from icalendar.timezone.zoneinfo import ZONEINFO
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.models import AvailabilityWindow, Booking, BookingStatus, BusyTime, CalendarSettings, Slot

log = logging.getLogger(__name__)

ZURICH = ZoneInfo("Europe/Zurich")
HORIZON = timedelta(days=28)  # FR-32: the next four weeks
# Idea of CS 2 (review of PR #14): after this long without a successful read, the overview says so;
# otherwise old busy times would count without anyone noticing.
FAILING_AFTER = timedelta(hours=24)
MAX_BYTES = 5 * 1024 * 1024
MAX_REDIRECTS = 3
FETCH_SECONDS = 20  # all hops together; httpx's timeout is per connect and per read, not in all
MAX_BUSY = 2000  # per student; a calendar with more in four weeks is cut off
MAX_EVENTS = 20_000  # events looked at, busy or free; a calendar with more is cut off
PARSE_SECONDS = 5
FINE_FREQUENCIES = {"SECONDLY", "MINUTELY"}  # no real calendar repeats that often
# All rules together, events from their start until the end of the four weeks, time zones until
# ZONE_HORIZON after it (an event far in the future converts its time as well). Expanding costs
# about a microsecond per repetition, so this is well under a second; a weekly meeting since 1990
# is about 2000, a daily one since 1990 about 13 000, a time zone since 1601 (Outlook) 2 x 525.
MAX_OCCURRENCES = 100_000
ZONE_HORIZON = timedelta(days=100 * 365)
ZONE_PARTS = {"STANDARD", "DAYLIGHT"}  # the rules inside a VTIMEZONE
# The shortest length of each period, so the estimate is never too low.
PERIOD_SECONDS = {
    "SECONDLY": 1,
    "MINUTELY": 60,
    "HOURLY": 3600,
    "DAILY": 86_400,
    "WEEKLY": 7 * 86_400,
    "MONTHLY": 28 * 86_400,
    "YEARLY": 365 * 86_400,
}
# BY-rules that can add repetitions within one period (FREQ=DAILY;BYHOUR=0,…,23;BYMINUTE=0,…,59 is
# every minute). Counting each of them as a factor overestimates rules where they only filter, which
# errs on the safe side.
BY_RULES = (
    "BYSECOND",
    "BYMINUTE",
    "BYHOUR",
    "BYDAY",
    "BYMONTHDAY",
    "BYYEARDAY",
    "BYWEEKNO",
    "BYMONTH",
    "BYSETPOS",
)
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


Address = ipaddress.IPv4Address | ipaddress.IPv6Address


def _check_host(url: str) -> Address:
    """The address to connect to: every address of the host must be public. IPv4 first, since
    Azure Container Apps connect out over IPv4."""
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
    return min(addresses, key=lambda a: (a.version, str(a)))


def pinned(url: str, address: Address) -> tuple[str, dict[str, str], dict[str, str]]:
    """The request to ``url``, sent to ``address``: the URL with the address instead of the name,
    the name in the Host header and for TLS (SNI and certificate check)."""
    parts = urlsplit(url)
    literal = f"[{address}]" if address.version == 6 else str(address)
    target = parts._replace(netloc=literal).geturl()
    headers = {
        "Host": parts.hostname,
        "User-Agent": "SanktReady-Calendar/1.0",
        "Accept": "text/calendar",
    }
    return target, headers, {"sni_hostname": parts.hostname}


@contextmanager
def _open(url: str, address: Address, timeout: float):
    """GET ``url`` from ``address``, as a stream; tests replace this function."""
    target, headers, extensions = pinned(url, address)
    with httpx.Client(timeout=timeout, follow_redirects=False) as client:
        request = client.build_request("GET", target, headers=headers, extensions=extensions)
        response = client.send(request, stream=True)
        try:
            yield response
        finally:
            response.close()


def fetch(url: str) -> bytes:
    """GET the published calendar, within the fence described above. Every failure becomes a
    SourceError with a message for the student, never a 500 (review of the calendar)."""
    try:
        return _fetch(url)
    except SourceError:
        raise
    except Exception as error:  # e.g. httpx.InvalidURL, which is no httpx.HTTPError
        # Only the type: the message and the traceback may contain the link, which gives read
        # access to the student's calendar and must not end up in the logs (review of PR #14).
        log.warning("Reading a calendar link failed: %s", type(error).__name__)
        raise SourceError("This calendar link cannot be read. Check the link.") from None


def _remaining(deadline: float) -> float:
    left = deadline - clock.monotonic()
    if left <= 0:
        raise SourceError("The calendar server is too slow. Try again later.")
    return left


def _fetch(url: str) -> bytes:
    """The 20 seconds hold for all hops together, also for connecting and waiting for the
    headers (review of PR #14 by CS 2): each hop may wait at most half of what is left, once to
    connect and once per read, so it ends within the time left. Only the DNS lookup has its own
    timeout, the resolver's."""
    deadline = clock.monotonic() + FETCH_SECONDS
    for _ in range(MAX_REDIRECTS + 1):
        address = _check_host(url)
        try:
            with _open(url, address, timeout=min(10, _remaining(deadline) / 2)) as response:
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
                    _remaining(deadline)  # a server that sends drop by drop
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


def _rule_parts(calendar: Calendar) -> list:
    """All components with rules, time zones first: reading the start of an event in a time zone
    of the calendar already expands that time zone's rules."""
    parts = [c for c in calendar.walk() if "RRULE" in c or "RDATE" in c]
    return sorted(parts, key=lambda c: c.name not in ZONE_PARTS)


def _rules(component) -> list:
    rules = component.get("RRULE", [])
    return rules if isinstance(rules, list) else [rules]


def _repeats_too_often(calendar: Calendar) -> bool:
    return any(
        str(f).upper() in FINE_FREQUENCIES
        for part in _rule_parts(calendar)
        for rule in _rules(part)
        for f in rule.get("FREQ", [])
    )


def _estimated_occurrences(calendar: Calendar, end: datetime) -> int:
    """An upper bound of the repetitions the library computes, from each RRULE and RDATE."""
    total = 0
    for part in _rule_parts(calendar):
        # Extra dates (RDATE) are expanded as well, one by one.
        rdates = part.get("RDATE", [])
        for rdate in rdates if isinstance(rdates, list) else [rdates]:
            total += len(getattr(rdate, "dts", []))
        if "DTSTART" not in part:
            continue
        begins = _aware(part.decoded("DTSTART"))
        horizon = end + ZONE_HORIZON if part.name in ZONE_PARTS else end
        for rule in _rules(part):
            freq = str((rule.get("FREQ") or ["DAILY"])[0]).upper()
            interval = max(int((rule.get("INTERVAL") or [1])[0] or 1), 1)
            period = PERIOD_SECONDS.get(freq, 1) * interval
            until = horizon
            if rule.get("UNTIL"):
                until = min(until, _aware(rule["UNTIL"][0]))
            per_period = 1
            for by in BY_RULES:
                per_period *= max(len(rule.get(by) or []), 1)
            periods = max((until - begins).total_seconds(), 0) // period + 1
            count = periods * per_period
            if rule.get("COUNT"):
                count = min(count, max(int(rule["COUNT"][0]), 0))  # COUNT=-9 must not subtract
            total += int(count)
            if total > MAX_OCCURRENCES:
                return total
    return total


_ONE_AT_A_TIME = threading.Lock()
_ZONES = ZONEINFO()


@contextmanager
def _own_time_zones():
    """Read one calendar with an empty time zone cache and empty it again afterwards (see the
    top). Switching the provider is the library's way to empty it; it is the same provider."""
    with _ONE_AT_A_TIME:
        tzp.use(_ZONES)
        try:
            yield
        finally:
            tzp.use(_ZONES)


def parse_busy(ics: bytes, start: datetime, end: datetime) -> list[Interval]:
    """FR-32: only the busy intervals between ``start`` and ``end``, recurring events expanded,
    within the limits described at the top."""
    with _own_time_zones():
        return _parse_busy(ics, start, end)


def _parse_busy(ics: bytes, start: datetime, end: datetime) -> list[Interval]:
    try:
        calendar = Calendar.from_ical(ics)
    except Exception:  # the library raises many kinds of errors for broken files
        raise SourceError("This link does not lead to a calendar (.ics).") from None
    try:
        fine = _repeats_too_often(calendar)
        too_many = not fine and _estimated_occurrences(calendar, end) > MAX_OCCURRENCES
    except Exception:  # a broken rule, DTSTART or UNTIL (COUNT=abc): no 500 (review)
        raise SourceError("This link does not lead to a calendar (.ics).") from None
    if fine:
        raise SourceError("This calendar has events that repeat every minute or second.")
    if too_many:
        raise SourceError("This calendar has events that repeat too often to be read.")
    try:
        return _busy_between(calendar, start, end)
    except SourceError:
        raise
    except Exception:
        raise SourceError("This link does not lead to a calendar (.ics).") from None


def _busy_between(calendar: Calendar, start: datetime, end: datetime) -> list[Interval]:
    deadline = clock.monotonic() + PARSE_SECONDS
    busy: list[Interval] = []
    # after() expands one event at a time, in order of the start; between() would expand all
    # of them first (2.4 million for one event that repeats every second).
    for seen, event in enumerate(recurring_ical_events.of(calendar).after(start)):
        if seen >= MAX_EVENTS or len(busy) >= MAX_BUSY:
            break  # cut off, like a calendar with more than MAX_BUSY busy times
        if clock.monotonic() > deadline:
            raise SourceError("This calendar takes too long to read.")
        if "DTSTART" not in event:
            continue
        if _aware(event.decoded("DTSTART")) >= end:
            # In time order, so nothing later can start before ``end``. A day of margin, because
            # all-day dates are sorted as floating times, not in Zurich time.
            if _aware(event.decoded("DTSTART")) >= end + timedelta(days=1):
                break
            continue
        if _is_free(event):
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
    return sorted(busy)


def sync(db: Session, settings: CalendarSettings, now: datetime) -> None:
    """Read the connected calendar again and replace the stored busy times. A failure keeps the
    old busy times and records the reason, which the calendar page shows.

    Reading takes up to 20 seconds. If the student disconnected or pasted a new link meanwhile,
    nothing is written: the tick wrote the busy times of the old link back (review of PR #14 by
    CS 2). The row is locked and read again, so a disconnect waits until this is stored."""
    url = settings.source_url
    db.commit()  # no transaction stays open while the link is read
    busy: list[Interval] | None = None
    try:
        busy = parse_busy(fetch(url), now, now + HORIZON)
    except SourceError as error:
        message = str(error)[:200]
    current = db.scalar(
        select(CalendarSettings)
        .where(CalendarSettings.student_id == settings.student_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if current is None or current.source_url != url:
        db.rollback()
        return
    if busy is None:
        current.source_error = message
        db.commit()
        return
    store(db, current, busy, now)


def failing(settings: CalendarSettings | None, now: datetime) -> bool:
    """The connected calendar could not be read for FAILING_AFTER: ``source_synced_at`` stays at the
    last successful read, ``source_error`` holds the reason of the last failure."""
    return (
        settings is not None
        and settings.source_url is not None
        and settings.source_error is not None
        and settings.source_synced_at is not None
        and now - settings.source_synced_at >= FAILING_AFTER
    )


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


def overlaps(start: datetime, end: datetime, intervals: list[Interval]) -> bool:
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
    anything in ``blocked`` (busy times, own slots, own sessions) or each other (two windows that
    overlap on the same weekday gave the same start twice: review of PR #14). After a conflict
    the next quarter hour is tried, so a gap after a busy time is used."""
    length = timedelta(minutes=minutes)
    today = now.astimezone(ZURICH).date()
    found: list[datetime] = []
    taken = list(blocked)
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
                if utc_start <= now or overlaps(utc_start, utc_start + length, taken):
                    start += QUARTER  # try the next quarter hour, so no gap is missed
                    continue
                found.append(utc_start)
                taken.append((utc_start, utc_start + length))
                if len(found) >= MAX_PROPOSALS:
                    return sorted(found)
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
        s for s in slots if overlaps(s.start, s.start + timedelta(minutes=s.duration_minutes), busy)
    ]

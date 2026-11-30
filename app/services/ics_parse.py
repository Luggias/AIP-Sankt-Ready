"""Reading a published calendar (.ics) into busy times, in a process of its own (CS 1, FR-32).

The calendar comes from a link the student typed, so reading it is fenced (review of PR #14 by
CS 2, four rounds):

- Rules repeating every second or minute are refused, and so is a calendar whose rules would
  repeat more than MAX_OCCURRENCES times from their start (estimated from the rule before anything
  is expanded). This holds for events and for the time zones a calendar defines (VTIMEZONE), whose
  rules are expanded when a time is converted. Recurring events are then expanded one by one in
  time order; reading stops after MAX_BUSY busy times, MAX_EVENTS events or PARSE_SECONDS.
- Those checks only catch what they know. A rule that never matches (30 February, BYYEARDAY=366,
  ...) passed them, and the library searched day by day until the year 9999, without returning
  between two results, so the time limit never got a turn. Each calendar is therefore read in a
  process of its own, which is ended after HARD_SECONDS whatever it is doing; at most
  MAX_PARALLEL of them run at a time.
- The library keeps the time zones a calendar defines in a cache of the process, under their name,
  and keeps the first one: one calendar could change the times of the next. Each process reads one
  calendar, so its cache belongs to that calendar.
- Outlook writes its own time zones with Windows names ("W. Europe Standard Time", rules from
  1601), which the library expands for every repetition of a series: 40 weekly series since 2010
  took over 5 seconds. The Windows names are looked up as the zones they stand for
  (WINDOWS_TO_OLSON, part of the library) before anything is read, so the calendar's own
  definition is not used; with them the same calendar takes well under a second.

Only the standard library and icalendar are imported, so starting the process is cheap.
"""

import multiprocessing
import threading
import time as clock
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import recurring_ical_events
from icalendar import Calendar
from icalendar.timezone import tzp
from icalendar.timezone.windows_to_olson import WINDOWS_TO_OLSON

ZURICH = ZoneInfo("Europe/Zurich")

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


class SourceError(Exception):
    """A message for the student why the link cannot be used."""


HARD_SECONDS = PARSE_SECONDS + 3  # the process has to start as well
MAX_PARALLEL = 4  # memory: each process holds one calendar of up to 5 MB
MEMORY_BYTES = 1024**3

Interval = tuple[datetime, datetime]


@dataclass(frozen=True)
class Limits:
    """Read in the calling process, so tests can change them (the child does not see patches)."""

    max_busy: int
    max_events: int
    max_occurrences: int
    seconds: float


def limits() -> Limits:
    return Limits(MAX_BUSY, MAX_EVENTS, MAX_OCCURRENCES, PARSE_SECONDS)


def _windows_zones() -> None:
    """Look up every Windows name once: the library caches it as the zone it stands for, and a
    VTIMEZONE of the same name is then not used (see the top)."""
    for name in WINDOWS_TO_OLSON:
        tzp.timezone(name)


_windows_zones()  # at import, so the processes inherit it from the fork server
# A fork server: started once, it has imported this module and forks a fresh process per calendar
# (fork from the web server itself is unsafe while other threads hold locks).
_CONTEXT = multiprocessing.get_context("forkserver")
_CONTEXT.set_forkserver_preload([__name__])
_SLOTS = threading.BoundedSemaphore(MAX_PARALLEL)


def _child(sender, ics: bytes, start: datetime, end: datetime, limits: Limits) -> None:
    try:
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    except (ImportError, ValueError, OSError):  # not on every system (macOS)
        pass
    try:
        sender.send(("ok", parse(ics, start, end, limits)))
    except SourceError as error:
        sender.send(("error", str(error)))
    except BaseException:  # e.g. MemoryError: a message, no traceback with calendar data
        sender.send(("error", "This link does not lead to a calendar (.ics)."))
    finally:
        sender.close()


def parse_isolated(ics: bytes, start: datetime, end: datetime) -> list[Interval]:
    """``parse`` in a process of its own, ended after HARD_SECONDS (see the top)."""
    if not _SLOTS.acquire(timeout=HARD_SECONDS * 2):
        raise SourceError("Too many calendars are being read right now. Try again in a minute.")
    try:
        receiver, sender = _CONTEXT.Pipe(duplex=False)
        process = _CONTEXT.Process(
            target=_child, args=(sender, ics, start, end, limits()), daemon=True
        )
        process.start()
        sender.close()  # only the child writes; EOF if it dies
        try:
            if not receiver.poll(HARD_SECONDS):
                raise SourceError("This calendar takes too long to read.")
            status, value = receiver.recv()
        except EOFError:  # the process died (e.g. out of memory)
            raise SourceError("This link does not lead to a calendar (.ics).") from None
        finally:
            receiver.close()
            process.join(0.5)
            if process.is_alive():
                process.kill()
                process.join()
        if status == "error":
            raise SourceError(value)
        return value
    finally:
        _SLOTS.release()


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
            if total > MAX_OCCURRENCES:  # enough to refuse; the rest is not needed
                return total
    return total


def parse(ics: bytes, start: datetime, end: datetime, limits: Limits) -> list[Interval]:
    """Read the busy times, in this process; ``parse_isolated`` runs it in a process of its own."""
    try:
        calendar = Calendar.from_ical(ics)
    except Exception:  # the library raises many kinds of errors for broken files
        raise SourceError("This link does not lead to a calendar (.ics).") from None
    try:
        fine = _repeats_too_often(calendar)
        too_many = not fine and _estimated_occurrences(calendar, end) > limits.max_occurrences
    except Exception:  # a broken rule, DTSTART or UNTIL (COUNT=abc): no 500 (review)
        raise SourceError("This link does not lead to a calendar (.ics).") from None
    if fine:
        raise SourceError("This calendar has events that repeat every minute or second.")
    if too_many:
        raise SourceError("This calendar has events that repeat too often to be read.")
    try:
        return _busy_between(calendar, start, end, limits)
    except SourceError:
        raise
    except Exception:
        raise SourceError("This link does not lead to a calendar (.ics).") from None


def _busy_between(
    calendar: Calendar, start: datetime, end: datetime, limits: Limits
) -> list[Interval]:
    deadline = clock.monotonic() + limits.seconds
    busy: list[Interval] = []
    # after() expands one event at a time, in order of the start; between() would expand all
    # of them first (2.4 million for one event that repeats every second).
    for seen, event in enumerate(recurring_ical_events.of(calendar).after(start)):
        if seen >= limits.max_events or len(busy) >= limits.max_busy:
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

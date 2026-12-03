"""Reading a published calendar (.ics) into busy times, in a process of its own (CS 1, FR-32).

The calendar comes from a link the student typed, so reading it is fenced (review of PR #14 by
CS 2, four rounds):

- Rules repeating every second or minute are refused, and so is a calendar whose rules would
  repeat more than MAX_OCCURRENCES times from their start (estimated from the rule before anything
  is expanded), or never move on (INTERVAL=0, review of #45 by CS 2). This holds for events and
  for the time zones a calendar defines (VTIMEZONE), whose rules are expanded when a time is
  converted. Recurring events are then expanded one by one in time order; reading stops after
  MAX_BUSY busy times, MAX_EVENTS events or PARSE_SECONDS.
- Those checks only catch what they know. A rule that never matches (30 February, BYYEARDAY=366,
  ...) passed them, and the library searched day by day until the year 9999, without returning
  between two results, so the time limit never got a turn. Each calendar is therefore read in a
  process of its own, which is ended after HARD_SECONDS whatever it is doing.
- The library keeps the time zones a calendar defines in a cache of the process, under their name,
  and keeps the first one: one calendar could change the times of the next. Each process reads one
  calendar, so its cache belongs to that calendar.
- Outlook writes its own time zones with Windows names ("W. Europe Standard Time", rules from
  1601), which the library expands for every repetition of a series: 40 weekly series since 2010
  took over 5 seconds. The Windows names are looked up as the zones they stand for
  (WINDOWS_TO_OLSON, part of the library) before anything is read, so the calendar's own
  definition is not used; with them the same calendar takes well under a second. That definition
  may also be out of date: an Outlook from before 2022 still gives Fiji summer time.

Memory and the container (fifth round): the app runs in 0.5 GiB with uvicorn in the same
container, and a 5 MB calendar could take over 1 GB to read (a CATEGORIES line of nothing but
commas). So:

- Before a process starts, a calendar with more than MAX_LINES lines or MAX_COMPONENTS
  components is refused (counted without copying anything).
- The process keeps only the properties busy times need (KEEP) before the library reads the
  calendar: titles, descriptions, attendees and categories are never parsed, and never held
  (FR-32). The values of what is kept are counted (MAX_VALUES).
- Each process may use MEMORY_BYTES; at most one runs for the pages and one for the tick
  (SLOTS), and the kernel ends such a process first when memory runs out (oom_score_adj).
- Outlook and Exchange also write time zones under names that are not Windows names
  ("Customized Time Zone", translated names), with rules from 1601. One whose rules are those of
  a common zone (KNOWN_RULES: Central Europe, the UK, Eastern Europe, the four US zones) is read
  as that zone, like a Windows name. Any other rule of a time zone that starts before 1970 and runs
  on starts in 1970 instead: the times since then are the same, and there are 56 years to expand
  instead of 425.
- That was still slow for the other zones (review of #45 by CS 2): the library converts a time in
  such a zone by going through its changes from the start, for each comparison, and 40 weekly
  series in Sydney's rules took 9.6 s, more than PARSE_SECONDS. A zone in Outlook's shape (one
  STANDARD and one DAYLIGHT, each on the nth or last weekday of a month every year) is therefore
  made from its rules as a zoneinfo zone (_zone_of_rules), which costs as much as a named zone.
  Its rules then hold for every year, also before its start; busy times are never that old. In
  the hour skipped in spring it reads a time as before the change, as a named zone does; the
  library's own reading took it as after it.

Only the standard library and icalendar are imported, so starting the process is cheap.
"""

import io
import multiprocessing
import multiprocessing.forkserver
import os
import re
import struct
import sys
import threading
import time as clock
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import recurring_ical_events
from icalendar import Calendar
from icalendar.timezone import tzp
from icalendar.timezone.windows_to_olson import WINDOWS_TO_OLSON
from icalendar.timezone.zoneinfo import ZONEINFO

ZURICH = ZoneInfo("Europe/Zurich")

MAX_BUSY = 2000  # per student; a calendar with more in four weeks is cut off
MAX_EVENTS = 20_000  # events looked at, busy or free; a calendar with more is cut off
# On the 0.25 vCPU of Azure, 40 weekly Outlook series since 2010 take 4.5 s (1 s on a laptop):
# 8 s leave room (sixth round).
PARSE_SECONDS = 8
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


class Busy(SourceError):
    """No process is free right now: try later. Not a fault of the calendar (fifth round)."""


HARD_SECONDS = PARSE_SECONDS + 3  # the process has to start as well
# One process for the pages and one for the tick, so the tick is never kept waiting by tries
# from the pages, and two processes and uvicorn fit in the container (fifth round).
SLOTS = {"page": threading.BoundedSemaphore(1), "tick": threading.BoundedSemaphore(1)}
WAIT_SECONDS = 1  # for a free process; then Busy
# Address space of one process (VmPeak). Measured on Linux (python:3.13-slim, 0.25 vCPU, 512 MiB),
# with uvicorn and click preloaded as in the container: a process starts at 50 MB, 12 000 small
# events take 115 MB, 8000 events with descriptions (6 MB) 103 MB. Two of them, uvicorn (130 MB)
# and the fork server stay well below the container's 512 MiB.
MEMORY_BYTES = 128 * 1024**2
MAX_LINES = 250_000  # 5 MB in lines of 20 bytes; real calendars have longer lines
MAX_COMPONENTS = 12_000  # events, time zones and their parts; a busy student has a few thousand
MAX_VALUES = 100_000  # values of the kept properties beyond one each, and each RDATE or EXDATE
CPU_SECONDS = HARD_SECONDS  # of processor time; the process also runs at a lower priority
# The components busy times are read from; any other (VALARM, VTODO, ...) is skipped whole:
# Google and Outlook add a reminder (VALARM) to many events (sixth round).
COMPONENTS = {b"VCALENDAR", b"VEVENT", b"VTIMEZONE", b"STANDARD", b"DAYLIGHT"}
LISTS = {b"RDATE", b"EXDATE"}  # each line is a value, also with a single date
BOM = b"\xef\xbb\xbf"  # some exports from Windows start with it (sixth round)
# What busy times are read from (see _busy_between and recurring_ical_events); the rest is
# dropped before parsing.
KEEP = {
    b"BEGIN",
    b"END",
    b"DTSTART",
    b"DTEND",
    b"DURATION",
    b"RRULE",
    b"RDATE",
    b"EXDATE",
    b"RECURRENCE-ID",
    b"UID",
    b"SEQUENCE",
    b"TRANSP",
    b"STATUS",
    b"X-MICROSOFT-CDO-BUSYSTATUS",
    b"TZID",
    b"TZOFFSETFROM",
    b"TZOFFSETTO",
    b"X-WR-TIMEZONE",
}
ZONE_START = 1970  # see the top
# (standard offset, summer offset, the change to standard time and to summer time as month, day
# and local time): the zone. With the time of the change, so a zone with the same days but another
# hour (Chisinau, Havana) is not taken for one of these (sixth round).
_EU = (b"10", b"-1SU", b"3", b"-1SU")
_US = (b"11", b"1SU", b"3", b"2SU")
KNOWN_RULES = {
    (b"+0000", b"+0100", *_EU, b"020000", b"010000"): b"Europe/London",
    (b"+0100", b"+0200", *_EU, b"030000", b"020000"): b"Europe/Zurich",
    (b"+0200", b"+0300", *_EU, b"040000", b"030000"): b"Europe/Athens",
    (b"-0500", b"-0400", *_US, b"020000", b"020000"): b"America/New_York",
    (b"-0600", b"-0500", *_US, b"020000", b"020000"): b"America/Chicago",
    (b"-0700", b"-0600", *_US, b"020000", b"020000"): b"America/Denver",
    (b"-0800", b"-0700", *_US, b"020000", b"020000"): b"America/Los_Angeles",
}
_NAME = re.compile(rb"[A-Za-z0-9-]*")
_QUOTED = re.compile(rb'"[^"]*"')
_OLD_START = re.compile(rb"(DTSTART(?:;[^:]*)?:)(\d{4})(\d{4})", re.IGNORECASE)
_UNTIL = re.compile(rb"UNTIL=(\d{4})", re.IGNORECASE)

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


WEEKDAYS = {"SU": 0, "MO": 1, "TU": 2, "WE": 3, "TH": 4, "FR": 5, "SA": 6}  # as POSIX counts
# The nth weekday of the month, 1 to 4, or the last (-1): what a POSIX rule can say (M.w.d).
_NTH_WEEKDAY = re.compile(r"\+?([1-4]|-1)(SU|MO|TU|WE|TH|FR|SA)")


def _rule_zone(name: str, rule: str) -> ZoneInfo:
    """A zoneinfo zone whose POSIX ``rule`` holds for every time: a TZif file (RFC 8536,
    version 2) without changes of its own, one kind of time and the rule at its end. zoneinfo
    cannot copy it deeply or pickle it; the events are copied flat, and only UTC leaves."""
    # How many UT and standard flags, leap seconds, changes, kinds of time, letters of names
    counts = struct.pack(">6l", 0, 0, 0, 0, 1, 1)
    block = struct.pack(">lBB", 0, 0, 0) + b"\0"  # the kind of time, unused with the rule
    head = b"TZif2" + bytes(15) + counts
    data = head + block + head + block + f"\n{rule}\n".encode()  # version 1, then 2 and the rule
    return ZoneInfo.from_file(io.BytesIO(data), key=name)


def _posix_offset(offset: timedelta) -> str:
    """POSIX counts the hours west of UTC: +10:00 is -10."""
    seconds = -int(offset.total_seconds())
    hours, rest = divmod(abs(seconds), 3600)
    return f"{'-' if seconds < 0 else ''}{hours}:{rest // 60:02}:{rest % 60:02}"


def _posix_change(part) -> str | None:
    """The yearly change of a STANDARD or DAYLIGHT as POSIX writes it (M10.1.0/02:00:00, the
    first Sunday of October at 02:00 before the change), or None if it says more than that.
    Offsets and times are what icalendar accepts (under 24 hours), which POSIX can write."""
    rule, start = part.get("RRULE"), getattr(part.get("DTSTART"), "dt", None)
    if not hasattr(rule, "keys") or not isinstance(start, datetime) or start.tzinfo:
        return None  # no rule, more than one, a date without a time, or not in local time
    if "RDATE" in part or set(rule) - {"FREQ", "INTERVAL", "BYMONTH", "BYDAY"}:
        return None  # an end (UNTIL, COUNT), another day (BYMONTHDAY, ...), extra dates
    if [str(f).upper() for f in rule.get("FREQ", [])] != ["YEARLY"]:
        return None
    if [int(i) for i in rule.get("INTERVAL", [1])] != [1]:
        return None
    months, days = rule.get("BYMONTH", []), rule.get("BYDAY", [])
    if len(months) != 1 or len(days) != 1 or not str(months[0]).isdigit():
        return None  # vMonth: 5L would be a leap month (RFC 7529)
    day = _NTH_WEEKDAY.fullmatch(str(days[0]).upper())
    if day is None or not 1 <= int(str(months[0])) <= 12:
        return None
    week = 5 if day[1] == "-1" else int(day[1])  # 5: the last in the month
    return f"M{int(str(months[0]))}.{week}.{WEEKDAYS[day[2]]}/{start:%H:%M:%S}"


def _zone_of_rules(component) -> ZoneInfo | None:
    """A VTIMEZONE in Outlook's shape as a zoneinfo zone (see the top), else None: exactly one
    STANDARD and one DAYLIGHT, each from the other's offset to its own, on the nth or last
    weekday of a month every year."""
    standard = [p for p in component.subcomponents if p.name == "STANDARD"]
    daylight = [p for p in component.subcomponents if p.name == "DAYLIGHT"]
    if len(standard) != 1 or len(daylight) != 1:
        return None
    (winter,), (summer,) = standard, daylight
    try:
        offsets = [p[key].td for p in (winter, summer) for key in ("TZOFFSETFROM", "TZOFFSETTO")]
    except (KeyError, AttributeError):
        return None
    winter_from, winter_to, summer_from, summer_to = offsets
    to_summer, to_winter = _posix_change(summer), _posix_change(winter)
    if winter_from != summer_to or summer_from != winter_to or not to_summer or not to_winter:
        return None
    if to_summer.split(".")[0] == to_winter.split(".")[0]:
        # Both changes in one month: on the same day POSIX takes summer time all year, the library
        # standard time; no zone does that (review of #45 by CS 2)
        return None
    rule = f"STD{_posix_offset(winter_to)}DST{_posix_offset(summer_to)},{to_summer},{to_winter}"
    return _rule_zone(str(component.get("TZID", "")), rule)


class _Zones(ZONEINFO):
    """icalendar's zones from zoneinfo, with the time zones of a calendar in Outlook's shape made
    by _zone_of_rules; any other one as the library makes it."""

    def create_timezone(self, tz):
        try:
            made = _zone_of_rules(tz)
        except ValueError:  # a rule zoneinfo refuses: the library's reading, not a broken calendar
            made = None  # (review of #45 by CS 2; no such rule is known today)
        return made or super().create_timezone(tz)


def _windows_zones() -> None:
    """Look up every Windows name once: the library caches it as the zone it stands for, and a
    VTIMEZONE of the same name is then not used (see the top)."""
    for name in WINDOWS_TO_OLSON:
        tzp.timezone(name)


# At import, so the processes inherit both from the fork server. The provider first: a new one
# starts with an empty cache.
tzp.use(_Zones())
_windows_zones()
# A fork server: started once, it has imported this module (and the main module, which each
# process would otherwise import again: uvicorn and click) and forks a fresh process per calendar
# (fork from the web server itself is unsafe while other threads hold locks).
_CONTEXT = multiprocessing.get_context("forkserver")
_CONTEXT.set_forkserver_preload(["__main__", __name__])
TOO_LARGE = "This calendar is too large to read."
NOT_NOW = "Calendars cannot be read right now. Try again later."
# What the fork server may see of the environment; everything else (SECRET_KEY, DATABASE_URL,
# the mail key, ...) stays with the web server (sixth round).
SAFE_ENV = {"PATH", "HOME", "LANG", "TZ", "TMPDIR", "VIRTUAL_ENV", "PYTHONPATH", "SYSTEMROOT"}
IN_FORK_SERVER = "SANKT_READY_FORK_SERVER"  # set in its environment only


def start_fork_server() -> None:
    """Start the fork server now, without the secrets in its environment: it and every process
    it forks inherit it. Called by app/main.py while the web server starts and has no other
    threads, and by ensure_fork_server after a crash, in the middle of operation (see there).
    Never at the import of this module: the fork server imports it too and would start another
    one, and so on. The process also clears its environment before reading (_fence). In the fork
    server itself (it imports the main module,
    which may import app.main) nothing happens: that would start one fork server after another."""
    if os.environ.get(IN_FORK_SERVER):
        return
    saved = dict(os.environ)
    try:
        for name in list(os.environ):
            if name not in SAFE_ENV and not name.startswith(("LC_", "PYTHON")):
                del os.environ[name]
        os.environ[IN_FORK_SERVER] = "1"
        multiprocessing.forkserver.ensure_running()
    finally:
        os.environ.clear()
        os.environ.update(saved)


_FORK_SERVER_LOCK = threading.Lock()


def _fork_server_down() -> bool:
    """Whether the fork server has died (Linux, from /proc; elsewhere assumed alive). Read
    without waiting for it: multiprocessing does that itself when it starts a new one."""
    pid = getattr(multiprocessing.forkserver._forkserver, "_forkserver_pid", None)
    if pid is None or not sys.platform.startswith("linux"):
        return False  # not started yet (app/main.py does that), or not Linux
    try:
        with open(f"/proc/{pid}/stat") as file:
            state = file.read().rsplit(")", 1)[1].split()[0]
    except (OSError, IndexError):
        return True
    return state in ("Z", "X")


def ensure_fork_server() -> None:
    """Before each process: a fork server that died is started again without the secrets, not
    by multiprocessing with the full environment (seventh round: after a kill -9 the new one and
    its processes showed SECRET_KEY). Only then is the environment changed for a moment. The app
    reads its settings once at the start (app/config.py); a library that read the environment in
    that very moment would miss the removed variables, which only happens after such a crash."""
    with _FORK_SERVER_LOCK:
        if _fork_server_down():
            start_fork_server()


def slot_free(user: str) -> bool:
    """Whether a process for ``user`` is free right now; a hint, not a reservation."""
    slot = SLOTS[user]
    if not slot.acquire(blocking=False):
        return False
    slot.release()
    return True


def _fence() -> None:
    """In the process, before the calendar is read (fifth and sixth round): no environment, at
    most MEMORY_BYTES of address space and CPU_SECONDS of processor time, a lower priority than
    uvicorn (0.25 vCPU), and the first to go when memory runs out. On Linux, where the app runs,
    a limit that cannot be set means no reading."""
    os.environ.clear()
    with suppress(OSError):
        os.nice(10)
    with suppress(OSError), open("/proc/self/oom_score_adj", "w") as file:  # Linux only
        file.write("1000")
    try:
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
        resource.setrlimit(resource.RLIMIT_CPU, (CPU_SECONDS, CPU_SECONDS + 1))
    except (ImportError, ValueError, OSError):  # not on every system (macOS)
        if sys.platform.startswith("linux"):
            raise SourceError(NOT_NOW) from None


def _child(sender, ics: bytes, start: datetime, end: datetime, limits: Limits) -> None:
    try:
        _fence()
        answer = ("ok", parse(ics, start, end, limits))
    except SourceError as error:
        answer = ("error", str(error))
    except MemoryError:
        answer = ("error", TOO_LARGE)
    except BaseException:  # a message, no traceback with calendar data
        answer = ("error", "This link does not lead to a calendar (.ics).")
    try:
        sender.send(answer)
    except OSError:  # the web server stopped waiting (HARD_SECONDS): nobody to tell
        pass
    finally:
        sender.close()


def check_size(ics: bytes) -> None:
    """Counted in the web server before a process starts, without parsing anything. Only a first
    sieve: the process counts again, after unfolding (prepare)."""
    if ics.count(b"\n") > MAX_LINES or ics.upper().count(b"BEGIN:VEVENT") > MAX_COMPONENTS:
        raise SourceError(TOO_LARGE)


def parse_isolated(
    ics: bytes, start: datetime, end: datetime, user: str = "page", wait: float | None = None
) -> list[Interval]:
    """``parse`` in a process of its own, ended after HARD_SECONDS (see the top). ``user``:
    "page" or "tick", each with a process of its own (SLOTS); Busy if it is taken for longer
    than ``wait`` (WAIT_SECONDS by default)."""
    check_size(ics)
    slot = SLOTS[user]
    if not slot.acquire(timeout=WAIT_SECONDS if wait is None else wait):
        raise Busy("Too many calendars are being read right now. Try again in a minute.")
    try:
        receiver, sender = _CONTEXT.Pipe(duplex=False)
        process = None
        try:
            process = _CONTEXT.Process(
                target=_child, args=(sender, ics, start, end, limits()), daemon=True
            )
            ensure_fork_server()
            process.start()
            sender.close()  # only the child writes; EOF if it dies
            if not receiver.poll(HARD_SECONDS):
                raise SourceError("This calendar takes too long to read.")
            status, value = receiver.recv()
        except EOFError:  # the process died: its CPU limit, or the kernel short of memory, which
            # ends it first also when another process needs the memory (sixth round)
            raise SourceError("This calendar could not be read. Try again later.") from None
        except OSError:  # the process could not start (e.g. no memory to fork)
            raise Busy("Calendars cannot be read right now. Try again in a minute.") from None
        finally:
            sender.close()
            receiver.close()
            if process is not None and process.pid is not None:
                process.join(0.5)
                if process.is_alive():
                    process.kill()
                    process.join()
        if status == "error":
            raise SourceError(value)
        return value
    finally:
        slot.release()


def _unfolded(ics: bytes):
    """(name, unfolded line) of the properties in KEEP; the others are skipped unread."""
    parts: list[bytes] = []
    name = b""
    for raw in ics.split(b"\n"):
        line = raw.rstrip(b"\r")
        if line[:1] in (b" ", b"\t"):  # the continuation of a folded line
            if parts:
                parts.append(line[1:])
            continue
        if parts:
            yield name, b"".join(parts)
            parts = []
        name = _NAME.match(line)[0].upper()
        if name in KEEP:
            parts.append(line)
    if parts:
        yield name, b"".join(parts)


def _properties(ics: bytes):
    """(name, line) of the properties in KEEP inside the COMPONENTS; any other component is
    skipped whole. BEGIN and END come written plainly ("BEGIN:VEVENT"), also when they had
    parameters or were folded, so nothing after this misses a component (sixth round)."""
    skipped = 0  # depth inside a skipped component
    for name, line in _unfolded(ics):
        if name in (b"BEGIN", b"END"):
            component = _value(line).upper()
            if skipped or (name == b"BEGIN" and component not in COMPONENTS):
                skipped += 1 if name == b"BEGIN" else -1
                continue
            yield name, name + b":" + component
        elif not skipped:
            yield name, line


def _from_1970(part: list[bytes]) -> list[bytes]:
    """A STANDARD or DAYLIGHT whose rule starts before 1970 and runs on starts in 1970 (see the
    top). Not with COUNT (the last repetition would move) or an UNTIL before 1970."""
    rule = next((line for line in part if line[:5].upper() == b"RRULE"), None)
    if rule is None or b"COUNT=" in rule.upper():
        return part
    until = _UNTIL.search(rule)
    if until and int(until[1]) < ZONE_START:
        return part
    moved = []
    for line in part:
        start = _OLD_START.match(line)
        if start and int(start[2]) < ZONE_START:
            day = b"0228" if start[3] == b"0229" else start[3]  # 1970 is no leap year
            line = start[1] + str(ZONE_START).encode() + day + line[start.end() :]
        moved.append(line)
    return moved


def _value(line: bytes) -> bytes:
    return line.partition(b":")[2].strip()


def _rule(line: bytes) -> dict[bytes, bytes]:
    parts = (item.partition(b"=") for item in _value(line).upper().split(b";"))
    return {key: value for key, _, value in parts}


def _known_zone(zone: list[bytes]) -> bytes | None:
    """The zone of KNOWN_RULES whose rules these are, from the parts that run on (an RRULE
    without UNTIL): exactly one STANDARD and one DAYLIGHT."""
    current: dict[bytes, tuple[bytes, dict[bytes, bytes], bytes]] = {}
    kind = offset = rule = at = None
    for line in zone:
        upper = line.upper()
        if upper in (b"BEGIN:STANDARD", b"BEGIN:DAYLIGHT"):
            kind, offset, rule, at = upper[6:], None, None, None
        elif upper.startswith(b"TZOFFSETTO"):
            offset = _value(line)
        elif upper.startswith(b"RRULE"):
            rule = _rule(line)
        elif upper.startswith(b"DTSTART"):
            at = _value(line)[-6:]  # the local time of the change, e.g. 030000
        elif upper.startswith(b"END:") and kind is not None:
            if rule is not None and b"UNTIL" not in rule and b"COUNT" not in rule:
                if kind in current:
                    return None  # two rules that run on: not a zone we know
                current[kind] = (offset or b"", rule, at or b"")
            kind = None
    if set(current) != {b"STANDARD", b"DAYLIGHT"}:
        return None
    (std, std_rule, std_at), (dst, dst_rule, dst_at) = current[b"STANDARD"], current[b"DAYLIGHT"]
    days = tuple(r.get(by, b"") for r in (std_rule, dst_rule) for by in (b"BYMONTH", b"BYDAY"))
    return KNOWN_RULES.get((std, dst, *days, std_at, dst_at))


def _known_zones(lines: list[bytes]) -> list[bytes]:
    """Each VTIMEZONE with the rules of a zone in KNOWN_RULES is left out, and its name in the
    TZID of the events becomes the name of that zone (see the top)."""
    names: dict[bytes, bytes] = {}
    kept: list[bytes] = []
    zone: list[bytes] | None = None
    for line in lines:
        upper = line.upper()
        if upper == b"BEGIN:VTIMEZONE":
            zone = [line]
            continue
        if zone is None:
            kept.append(line)
            continue
        zone.append(line)
        if upper == b"END:VTIMEZONE":
            tzid = next((_value(z) for z in zone if z.upper().startswith(b"TZID")), b"")
            known = _known_zone(zone)
            if known and tzid:
                names[tzid.strip(b'"')] = known
            else:
                kept.extend(zone)
            zone = None
    if not names:
        return kept
    pattern = re.compile(
        rb";TZID=(?:\"("
        + b"|".join(map(re.escape, names))
        + rb")\"|("
        + b"|".join(map(re.escape, names))
        + rb"))(?=[;:])",
        re.IGNORECASE,
    )
    lookup = {name.upper(): zone for name, zone in names.items()}
    return [
        pattern.sub(lambda m: b";TZID=" + lookup[(m[1] or m[2]).upper()], line) for line in kept
    ]


def prepare(ics: bytes) -> bytes:
    """What the library reads: the properties in KEEP, time zones of KNOWN_RULES by their name,
    other time zones from 1970 (see the top)."""
    kept: list[bytes] = []
    part: list[bytes] | None = None  # a STANDARD or DAYLIGHT, decided at its end
    values = components = 0
    for name, line in _properties(ics.removeprefix(BOM)):
        # Commas also in parameters, except inside quotes (a TZID of Outlook has five)
        values += _QUOTED.sub(b"", line).count(b",") + (name in LISTS)
        components += name == b"BEGIN"
        if values > MAX_VALUES or components > MAX_COMPONENTS:
            raise SourceError(TOO_LARGE)
        if line in (b"BEGIN:STANDARD", b"BEGIN:DAYLIGHT"):
            part = [line]
        elif part is not None:
            part.append(line)
            if name == b"END":
                kept.extend(_from_1970(part))
                part = None
        else:
            kept.append(line)
    return b"\r\n".join(_known_zones(kept)) + b"\r\n"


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
            interval = int((rule.get("INTERVAL") or [1])[0])
            if interval < 1:  # never moves on: the library searched forever in a time zone
                raise ValueError("INTERVAL below 1")  # (review of #45 by CS 2): a broken rule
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
        calendar = Calendar.from_ical(prepare(ics))
    except SourceError:
        raise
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

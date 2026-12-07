"""The connected calendars (CS 1): busy times, proposed slots, warnings. FR-31 to FR-34, FR-38.

A student connects a calendar by pasting the link of a published calendar (.ics): in Outlook
"Publish a calendar" with "Can view when I'm busy", in Google the "secret address in iCal format",
in iCloud a public calendar. Up to three (#50, weekly of 2.12.2026); the student is busy when any
of them says so. No sign-in with Microsoft or Google: the HSG tenant does not let
students grant calendar rights to third-party apps (calendar spike, docs/plan-cs1.md).

- FR-32: the tick job reads each link every 10 minutes and stores only the start and end of busy
  times in the next four weeks. Titles, participants and contents are read by the parser but never
  stored or logged; Outlook's "busy only" link does not even contain them.
- FR-38: busy times that match one of the student's own sessions exactly (the invitation they
  accepted) do not count.
- FR-33: weekly windows and a duration give proposed slots that fit the calendar.
- FR-34: a free published slot that clashes with a busy time gets a quiet note on "Publish slots"
  (no mail: CS 1, 25.11.2026).

The server fetches a link the student typed, so the fetch is fenced (server-side request forgery):
only https on port 443, every address the host resolves to must be public, also after a
redirect, at most 3 redirects, 10 seconds in all (also while headers or the TLS handshake
trickle in: a watchdog closes the socket at the deadline) and 5 MB, also packed. The connection
goes to the address
that was checked, with the host name only for TLS and the Host header, so a DNS server that
answers differently the second time cannot redirect it into the own network (DNS rebinding,
review of PR #14 by CS 2).

Reading the file runs in a process of its own, within the limits described in
app/services/ics_parse.py (review of PR #14 by CS 2, four rounds).
"""

import ipaddress
import logging
import socket
import ssl
import threading
import time as clock
import zlib
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo

import certifi
import httpcore
from sqlalchemy import Row, delete, or_, select
from sqlalchemy.orm import Session

from app.models import AvailabilityWindow, Booking, BookingStatus, BusyTime, CalendarSource, Slot
from app.services import ics_parse
from app.services.ics_parse import Busy as Busy
from app.services.ics_parse import SourceError as SourceError  # callers catch busy.SourceError

log = logging.getLogger(__name__)

ZURICH = ZoneInfo("Europe/Zurich")
HORIZON = timedelta(days=28)  # FR-32: the next four weeks
# Idea of CS 2 (review of PR #14): after this long without a successful read, the overview says so;
# otherwise old busy times would count without anyone noticing.
FAILING_AFTER = timedelta(hours=24)
MAX_BYTES = 5 * 1024 * 1024
MAX_REDIRECTS = 3
# All hops together, also connecting, TLS and headers (_DeadlineStream). Real feeds answer within
# 2 s, and every second in the tick is taken from the other calendars (review of PR #14 by CS 2,
# eighth round: 10 in the tick). #32: the same when connecting, which had 20: a calendar that
# loads in 10 to 20 s could be connected but then failed in every tick.
FETCH_SECONDS = 10
MAX_PROPOSALS = 60
QUARTER = timedelta(minutes=15)

Interval = tuple[datetime, datetime]


def normalise_url(url: str) -> str:
    """The form in which a link is stored and compared (#50). webcal:// is https:// for our
    purpose (Apple and Outlook show links that way). Scheme and host in lower case and without
    the port 443: "HTTPS://Calendar.Example.com:443/x.ics" is the same calendar as
    "https://calendar.example.com/x.ics" (review of #60 by CS 2: it took two of the three places
    and was read twice in every tick). Path and query stay as they are: the secret in them can
    differ in case only. A link that _check_host refuses anyway stays as it was.

    Re-review of #60 by CS 2: also without a dot at the end of the host ("example.com." is the
    same host), a host in letters beyond ASCII in the form of the DNS ("bücher.ch" is
    "xn--bcher-kva.ch", as getaddrinfo looks it up anyway), and without a #fragment, which is never
    sent to the server."""
    url = url.strip()
    if url.lower().startswith("webcal://"):
        url = "https://" + url[len("webcal://") :]
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:  # a port that is no number
        return url
    if parts.scheme.lower() != "https" or not parts.hostname or "@" in parts.netloc:
        return url
    if ":" in parts.hostname:  # IPv6
        host = f"[{parts.hostname}]"
    else:
        try:  # lower case already; the codec of getaddrinfo
            host = parts.hostname.rstrip(".").encode("idna").decode("ascii")
        except UnicodeError:  # an empty or too long label: _check_host decides
            return url
    if port not in (None, 443):
        host = f"{host}:{port}"
    return parts._replace(scheme="https", netloc=host, fragment="").geturl()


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
    if not addresses or not all(_public(a) for a in addresses):
        raise SourceError("This calendar link cannot be read.")
    return min(addresses, key=lambda a: (a.version, str(a)))


# Azure's platform address (WireServer), reachable from every VM (seventh round)
AZURE_PLATFORM = ipaddress.ip_address("168.63.129.16")
NAT64 = ipaddress.ip_network("64:ff9b::/96")
COMPATIBLE = ipaddress.ip_network("::/96")  # IPv4-compatible, deprecated (::7f00:1 is 127.0.0.1)
SIIT = ipaddress.ip_network("::ffff:0:0:0/96")  # IPv4-translated (::ffff:0:7f00:1, eighth round)


def _public(address: Address) -> bool:
    """A public address, also for IPv6 forms that carry an IPv4 address: mapped (::ffff:a.b.c.d),
    NAT64 (64:ff9b::a.b.c.d), 6to4 and IPv4-compatible (seventh round)."""
    if address == AZURE_PLATFORM or not address.is_global:
        return False
    if address.version == 6:
        if address in COMPATIBLE or address in SIIT:
            return False
        embedded = address.ipv4_mapped  # 6to4 (2002::/16) is not global for Python already
        if address in NAT64:
            embedded = ipaddress.IPv4Address(int(address) & 0xFFFFFFFF)
        if embedded is not None:
            return _public(embedded)
    return True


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
        "Accept-Encoding": "identity",  # unpacked by _body, within MAX_BYTES (fifth round)
    }
    return target, headers, {"sni_hostname": parts.hostname}


# Fetches at a time, each holds up to 5 MB in the web server (sixth round): 3 for the pages and
# 1 for the tick, so tries from the pages never stop the tick (seventh round).
PAGE_FETCHES = 3
FETCHES = {"page": threading.BoundedSemaphore(PAGE_FETCHES), "tick": threading.BoundedSemaphore(1)}


class FetchBusy(Busy):
    """No fetch was free: nothing was loaded, so a try from the pages does not count."""


_TLS = ssl.create_default_context(cafile=certifi.where())  # as httpx did
REDIRECTS = {301, 302, 303, 307, 308}


class _DeadlineStream(httpcore.NetworkStream):
    """A connection that ends at ``deadline``: each read and write waits at most what is left,
    and a watchdog shuts the socket down at the deadline, so a server that sends its headers, a
    chunk header or the TLS handshake byte by byte cannot keep it open (sixth round)."""

    def __init__(self, stream: httpcore.NetworkStream, deadline: float) -> None:
        self._stream = stream
        self._deadline = deadline
        self._watchdog = threading.Timer(max(deadline - clock.monotonic(), 0), self._shut)
        self._watchdog.daemon = True
        self._watchdog.start()

    def _shut(self) -> None:
        sock = self._stream.get_extra_info("socket")
        # The plain socket's shutdown, also below TLS: a blocked read returns at once.
        with suppress(OSError, TypeError):
            socket.socket.shutdown(sock, socket.SHUT_RDWR)

    def _left(self, timeout: float | None) -> float:
        left = self._deadline - clock.monotonic()
        if left <= 0:
            raise httpcore.ReadTimeout("The time for the calendar is up.")
        return left if timeout is None else min(timeout, left)

    def read(self, max_bytes: int, timeout: float | None = None) -> bytes:
        data = self._stream.read(max_bytes, self._left(timeout))
        if not data and clock.monotonic() >= self._deadline:
            # The watchdog shut the socket: for an answer without a length that would read as
            # its end, and a calendar cut off there could be stored (seventh round).
            raise httpcore.ReadTimeout("The time for the calendar is up.")
        return data

    def write(self, buffer: bytes, timeout: float | None = None) -> None:
        self._stream.write(buffer, self._left(timeout))

    def close(self) -> None:
        self._watchdog.cancel()
        self._stream.close()

    def start_tls(self, ssl_context, server_hostname=None, timeout=None):
        try:
            self._stream = self._stream.start_tls(ssl_context, server_hostname, self._left(timeout))
        except BaseException:  # httpcore then closes only the inner stream: no watchdog left
            self._watchdog.cancel()
            raise
        return self

    def get_extra_info(self, info: str):
        return self._stream.get_extra_info(info)


class _DeadlineBackend(httpcore.NetworkBackend):
    def __init__(self, deadline: float) -> None:
        self._deadline = deadline
        self._inner = httpcore.SyncBackend()

    def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        left = self._deadline - clock.monotonic()
        if left <= 0:
            raise httpcore.ConnectTimeout("The time for the calendar is up.")
        timeout = left if timeout is None else min(timeout, left)
        stream = self._inner.connect_tcp(host, port, timeout, local_address, socket_options)
        return _DeadlineStream(stream, self._deadline)

    def connect_unix_socket(self, path, timeout=None, socket_options=None):  # pragma: no cover
        raise httpcore.ConnectError("No unix sockets.")

    def sleep(self, seconds: float) -> None:  # pragma: no cover
        self._inner.sleep(seconds)


class _Response:
    """What _fetch needs of an answer: status, headers (lower case) and the raw body."""

    def __init__(self, response: httpcore.Response) -> None:
        self.status_code = response.status
        self.headers = {
            key.decode("latin-1").lower(): value.decode("latin-1")
            for key, value in response.headers
        }
        self.is_redirect = self.status_code in REDIRECTS and "location" in self.headers
        self._response = response

    def iter_raw(self):  # as sent, still packed if the server packed it
        return self._response.iter_stream()


@contextmanager
def _open(url: str, address: Address, deadline: float):
    """GET ``url`` from ``address``, as a stream, ended at ``deadline``; tests replace this."""
    target, headers, extensions = pinned(url, address)
    per_step = {"connect": 10, "read": 10, "write": 10, "pool": 10}
    with (
        httpcore.ConnectionPool(
            ssl_context=_TLS, max_connections=1, network_backend=_DeadlineBackend(deadline)
        ) as pool,
        pool.stream(
            "GET",
            target,
            headers=list(headers.items()),
            extensions=extensions | {"timeout": per_step},
        ) as response,
    ):
        yield _Response(response)


def fetch(url: str, user: str = "page") -> bytes:
    """GET the published calendar, within the fence described above. Every failure becomes a
    SourceError with a message for the student, never a 500 (review of the calendar). At most
    FETCHES at a time, for ``user`` "page" or "tick"; FetchBusy if none is free within a
    second."""
    slot = FETCHES[user]
    if not slot.acquire(timeout=1):
        raise FetchBusy("Too many calendars are being read right now. Try again in a minute.")
    try:
        return _fetch(url, FETCH_SECONDS)
    except SourceError:
        raise
    except (httpcore.TimeoutException, TimeoutError):
        raise SourceError("The calendar server is too slow. Try again later.") from None
    except Exception as error:  # e.g. httpcore.UnsupportedProtocol for a strange link
        # Only the type: the message and the traceback may contain the link, which gives read
        # access to the student's calendar and must not end up in the logs (review of PR #14).
        log.warning("Reading a calendar link failed: %s", type(error).__name__)
        raise SourceError("This calendar link cannot be read. Check the link.") from None
    finally:
        slot.release()


def _remaining(deadline: float) -> float:
    left = deadline - clock.monotonic()
    if left <= 0:
        raise SourceError("The calendar server is too slow. Try again later.")
    return left


def _fetch(url: str, seconds: float) -> bytes:
    """The 10 seconds hold for all hops together, also for connecting, the TLS handshake and
    the headers (review of PR #14 by CS 2, third and sixth round): every hop ends at the same
    deadline (_DeadlineStream). Only the DNS lookup has its own timeout, the resolver's."""
    deadline = clock.monotonic() + seconds
    for _ in range(MAX_REDIRECTS + 1):
        address = _check_host(url)
        _remaining(deadline)  # no new hop once the time is up
        try:
            with _open(url, address, deadline) as response:
                if response.is_redirect:
                    url = urljoin(url, response.headers.get("location", ""))
                    continue
                if response.status_code != 200:
                    raise SourceError(
                        f"The calendar server answered {response.status_code}. Is the calendar "
                        "still published?"
                    )
                return _body(response, deadline)
        except (httpcore.TimeoutException, TimeoutError):
            raise SourceError("The calendar server is too slow. Try again later.") from None
        except (httpcore.NetworkError, httpcore.ProtocolError, OSError):
            if clock.monotonic() >= deadline:  # the watchdog shut the socket
                raise SourceError("The calendar server is too slow. Try again later.") from None
            raise SourceError("The calendar could not be loaded. Try again later.") from None
    raise SourceError("The calendar link redirects too often.")


TOO_LARGE = "This calendar is too large to read (over 5 MB)."
CANNOT_UNPACK = "This calendar server sends the calendar in a form we cannot read."
# What a server may answer with although we ask for no compression; unpacked with zlib's own
# size limit. 32 + 15: a gzip or zlib header, found by zlib.
PACKED = {"gzip": 32 + 15, "x-gzip": 32 + 15, "deflate": 32 + 15}


def _body(response, deadline: float) -> bytes:
    """The answer, at most MAX_BYTES sent and at most MAX_BYTES once unpacked (fifth and sixth
    round). httpx would unpack each chunk whole before we see its size: 64 KiB of a gzip bomb are
    67 MB, in the web server. So the raw bytes are read and counted, and a packed answer is
    unpacked here, never more than what is left of MAX_BYTES at a time. Anything after the end of
    the packed data is refused: zlib would keep it, unlimited, without any output to count."""
    encoding = response.headers.get("content-encoding", "identity").strip().lower()
    if encoding not in ("", "identity") and encoding not in PACKED:
        raise SourceError(CANNOT_UNPACK)
    unpack = zlib.decompressobj(PACKED[encoding]) if encoding in PACKED else None
    body = bytearray()  # grows in place, no copy per chunk (review)
    sent = 0
    for chunk in response.iter_raw():
        sent += len(chunk)
        if sent > MAX_BYTES:
            raise SourceError(TOO_LARGE)
        if unpack is not None:
            if unpack.eof:  # more after the end of the packed data
                raise SourceError(CANNOT_UNPACK)
            try:
                chunk = unpack.decompress(chunk, MAX_BYTES + 1 - len(body))
            except zlib.error:  # not gzip or zlib (e.g. raw deflate of an old server)
                raise SourceError(CANNOT_UNPACK) from None
            if unpack.unconsumed_tail:  # more than MAX_BYTES in all
                raise SourceError(TOO_LARGE)
            if unpack.eof and unpack.unused_data:
                raise SourceError(CANNOT_UNPACK)
        body += chunk
        if len(body) > MAX_BYTES:
            raise SourceError(TOO_LARGE)
        _remaining(deadline)  # a server that sends drop by drop
    if unpack is not None:
        if not unpack.eof:  # cut off
            raise SourceError(CANNOT_UNPACK)
        body += unpack.flush()  # all input is unpacked by now; at most a few bytes are left
        if len(body) > MAX_BYTES:
            raise SourceError(TOO_LARGE)
    return bytes(body)


def parse_busy(
    ics: bytes, start: datetime, end: datetime, user: str = "page", wait: float | None = None
) -> list[Interval]:
    """FR-32: only the busy intervals between ``start`` and ``end``, recurring events expanded,
    read in a process of its own within the limits of app/services/ics_parse.py. ``user``: "page"
    or "tick" (ics_parse.SLOTS); ics_parse.Busy when no process is free."""
    return ics_parse.parse_isolated(ics, start, end, user, wait)


def sync(db: Session, source: CalendarSource | Row, now: datetime) -> bool:
    """Read a connected calendar again and replace its busy times; those of the student's other
    calendars stay (#50). ``source``: the calendar, or a row with its id, url and connected_at.
    A failure keeps the old busy times and records the reason, which the calendar page shows next
    to this calendar. False if the calendar was removed and nothing was stored, so the tick does
    not count it as read (review of #60 by CS 2).

    Reading takes up to 10 seconds. If the student removed the calendar meanwhile, nothing is
    written: the tick wrote the busy times of a removed link back (review of PR #14 by CS 2). The
    row is locked and read again, so a removal waits until this is stored. A link removed and
    connected again is a new row, told apart also by the time it was connected, since SQLite
    gives a deleted row's id to the next one (review of PR #41 by CS 2: the tick wrote its older
    result over what the connect had just read). And the tick loads the calendars that are due at
    its start: a calendar removed since then is not read at all."""
    source_id, link, connected_at = source.id, source.url, source.connected_at
    if connected_at_of(db, source_id) != connected_at:
        db.rollback()
        return False
    db.commit()  # no transaction stays open while the link is read
    busy: list[Interval] | None = None
    try:
        busy = parse_busy(fetch(link, "tick"), now, now + HORIZON, "tick")
    except ics_parse.Busy:  # not the calendar's fault: read later, no error on its page
        raise
    except SourceError as error:
        message = str(error)[:200]
    current = db.scalar(
        select(CalendarSource)
        .where(CalendarSource.id == source_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if current is None or current.connected_at != connected_at:
        db.rollback()
        return False
    if busy is None:
        current.error = message
        db.commit()
        return True
    store(db, current, busy, now)
    return True


def connected_at_of(db: Session, source_id: int) -> datetime | None:
    """When the calendar with this id was connected, as stored now (not the copy in ``db``);
    None if it is no longer connected."""
    return db.scalar(select(CalendarSource.connected_at).where(CalendarSource.id == source_id))


def failing(source: CalendarSource, now: datetime) -> bool:
    """The calendar could not be read for FAILING_AFTER: ``synced_at`` stays at the last
    successful read, ``error`` holds the reason of the last failure."""
    return (
        source.error is not None
        and source.synced_at is not None
        and now - source.synced_at >= FAILING_AFTER
    )


def host_of(url: str) -> str:
    """The host of a link, which the page shows so the student knows which calendar it is; never
    the link itself, which is secret."""
    try:
        return urlsplit(url).hostname or ""
    except ValueError:
        return ""


def label(name: str | None, url: str) -> str:
    """How the page and the mails call a calendar (#50): the student's name for it, or else the
    host of its link."""
    return name or host_of(url)


def sources_of(db: Session, student_id: int) -> list[CalendarSource]:
    """The student's connected calendars, in the order they were connected."""
    return list(
        db.scalars(
            select(CalendarSource)
            .where(CalendarSource.student_id == student_id)
            .order_by(CalendarSource.id)
        )
    )


def store(db: Session, source: CalendarSource, busy: list[Interval], now: datetime) -> None:
    """Replace the busy times of this calendar with ``busy``."""
    db.execute(delete(BusyTime).where(BusyTime.source_id == source.id))
    db.add_all(
        BusyTime(student_id=source.student_id, source_id=source.id, starts=s, ends=e)
        for s, e in busy
    )
    source.synced_at = now
    source.error = None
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
    until: datetime | None = None,
) -> list[datetime]:
    """FR-33: slot starts inside the windows of the next ``days`` days, one after the other
    (14:00, 15:00, ... for 60 minutes), on the quarter hour, in the future, and not overlapping
    anything in ``blocked`` (busy times, own slots, own sessions) or each other (two windows that
    overlap on the same weekday gave the same start twice: review of PR #14). After a conflict
    the next quarter hour is tried, so a gap after a busy time is used. Nothing ends after
    ``until``, where the known busy times end (review of PR #14, fourth round)."""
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
                if until is not None and utc_start + length > until:
                    break  # after the known busy times: on day 28 a busy time was ignored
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

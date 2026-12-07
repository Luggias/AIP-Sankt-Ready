"""The connected calendar without database (CS 1): reading busy times from an .ics (FR-32),
proposed slots (FR-33) and the fence around fetching a link the student typed.
"""

import gzip
import ipaddress
import logging
import os
import socket
import threading
import zlib
from contextlib import contextmanager
from datetime import UTC, datetime, time, timedelta
from time import thread_time
from zoneinfo import ZoneInfo

import pytest
from icalendar import Calendar
from icalendar.timezone.zoneinfo import ZONEINFO

from app.services import busy, ics_parse
from app.services.busy import Window, normalise_url, parse_busy, proposals
from domain.testing import utc, zurich

NOW = utc(2026, 12, 1, 8)  # Tuesday 1 Dec 2026, 09:00 in Zurich
END = NOW + timedelta(days=28)


def ics(*events: str) -> bytes:
    body = "".join(
        f"BEGIN:VEVENT\r\nUID:{i}@test\r\n{e}END:VEVENT\r\n" for i, e in enumerate(events)
    )
    return f"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:test\r\n{body}END:VCALENDAR\r\n".encode()


def processor_seconds(calendar: bytes, refused: str | None = None) -> float:
    """Processor time of reading ``calendar`` in this thread; with ``refused``, the message it is
    refused with. Not the wall time of the process of its own: that one has to start first and
    runs at a lower priority (nice 10), so with every core busy one second of reading there became
    4 to 8, and a refusal of a millisecond 3.8 s (three test suites at once, CS 2 on PR #39)."""
    started = thread_time()
    if refused is None:
        ics_parse.parse(calendar, NOW, END, ics_parse.limits())
    else:
        with pytest.raises(busy.SourceError, match=refused):
            ics_parse.parse(calendar, NOW, END, ics_parse.limits())
    return thread_time() - started


def test_fr32_only_start_and_end_of_busy_events():
    found = parse_busy(
        ics("DTSTART:20261202T130000Z\r\nDTEND:20261202T140000Z\r\nSUMMARY:Secret meeting\r\n"),
        NOW,
        END,
    )
    assert found == [(utc(2026, 12, 2, 13), utc(2026, 12, 2, 14))]  # no title kept anywhere


def test_fr32_free_tentative_and_cancelled():
    found = parse_busy(
        ics(
            "DTSTART:20261202T080000Z\r\nDTEND:20261202T090000Z\r\nTRANSP:TRANSPARENT\r\n",
            "DTSTART:20261202T100000Z\r\nDTEND:20261202T110000Z\r\nSTATUS:CANCELLED\r\n",
            "DTSTART:20261202T120000Z\r\nDTEND:20261202T130000Z\r\n"
            "X-MICROSOFT-CDO-BUSYSTATUS:FREE\r\n",
            "DTSTART:20261202T140000Z\r\nDTEND:20261202T150000Z\r\n"
            "X-MICROSOFT-CDO-BUSYSTATUS:TENTATIVE\r\n",
        ),
        NOW,
        END,
    )
    assert found == [(utc(2026, 12, 2, 14), utc(2026, 12, 2, 15))]  # tentative counts as busy


def test_fr32_recurring_events_are_expanded_within_four_weeks():
    weekly = "DTSTART:20261201T130000Z\r\nDTEND:20261201T140000Z\r\nRRULE:FREQ=WEEKLY\r\n"
    found = parse_busy(ics(weekly), NOW, END)
    assert [s for s, _ in found] == [utc(2026, 12, 1, 13) + timedelta(weeks=w) for w in range(4)]


def test_fr32_all_day_and_local_times_are_read_in_zurich_time():
    found = parse_busy(
        ics(
            "DTSTART;VALUE=DATE:20261203\r\nDTEND;VALUE=DATE:20261204\r\n",
            "DTSTART;TZID=Europe/Zurich:20261204T100000\r\n"
            "DTEND;TZID=Europe/Zurich:20261204T110000\r\n",
        ),
        NOW,
        END,
    )
    assert found == [
        (zurich(2026, 12, 3, 0), zurich(2026, 12, 4, 0)),
        (zurich(2026, 12, 4, 10), zurich(2026, 12, 4, 11)),
    ]


def test_fr32_events_are_cut_to_the_four_weeks():
    found = parse_busy(ics("DTSTART:20261130T000000Z\r\nDTEND:20261201T090000Z\r\n"), NOW, END)
    assert found == [(NOW, utc(2026, 12, 1, 9))]


def test_a_link_that_is_no_calendar():
    with pytest.raises(busy.SourceError, match="does not lead to a calendar"):
        parse_busy(b"<html>Sign in</html>", NOW, END)


def test_webcal_links_become_https():
    assert normalise_url(" webcal://p01-caldav.icloud.com/published/2/x ") == (
        "https://p01-caldav.icloud.com/published/2/x"
    )


@pytest.mark.parametrize(
    ("typed", "stored"),
    [
        # a dot at the end of the host is the same host
        ("https://calendar.example.com./x.ics", "https://calendar.example.com/x.ics"),
        # letters beyond ASCII in the form of the DNS, as getaddrinfo looks them up
        ("https://Bücher.ch/x.ics", "https://xn--bcher-kva.ch/x.ics"),
        ("https://XN--BCHER-KVA.ch/x.ics", "https://xn--bcher-kva.ch/x.ics"),
        # a fragment is never sent to the server; the query stays as it is
        ("https://calendar.example.com/x.ics?K=Ab#top", "https://calendar.example.com/x.ics?K=Ab"),
        # what _check_host decides stays as it was
        ("https://a..b/x.ics", "https://a..b/x.ics"),
        ("https://[::1]:443/x.ics", "https://[::1]/x.ics"),
    ],
)
def test_60_a_link_is_stored_in_one_form_also_with_a_dot_idn_or_fragment(typed, stored):
    """Re-review of #60 by CS 2: these still counted as other calendars."""
    assert normalise_url(typed) == stored


@pytest.mark.parametrize(
    ("url", "addresses"),
    [
        ("http://calendar.example.com/x.ics", ["93.184.216.34"]),  # not https
        ("https://calendar.example.com:8443/x.ics", ["93.184.216.34"]),  # other port
        ("https://user:pw@calendar.example.com/x.ics", ["93.184.216.34"]),
        ("https://localhost/x.ics", ["127.0.0.1"]),
        ("https://intranet.example.com/x.ics", ["10.0.0.5"]),
        ("https://metadata.example.com/x.ics", ["169.254.169.254"]),  # cloud metadata
        ("https://mixed.example.com/x.ics", ["93.184.216.34", "192.168.1.1"]),
    ],
)
def test_the_server_reads_only_public_https_addresses(monkeypatch, url, addresses):
    """Server-side request forgery: a typed link must not reach the app's own network."""
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **k: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 443)) for ip in addresses
        ],
    )
    with pytest.raises(busy.SourceError):
        busy._check_host(url)


def test_a_public_https_address_is_fine(monkeypatch):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))],
    )
    busy._check_host("https://outlook.office365.com/owa/calendar/x/calendar.ics")


TUESDAY = Window(weekday=1, earliest=time(14), latest=time(17))


def test_fr33_proposals_fill_the_window_one_after_the_other():
    starts = proposals([TUESDAY], 60, NOW, [], days=0)
    assert starts == [zurich(2026, 12, 1, h) for h in (14, 15, 16)]


def test_fr33_proposals_skip_busy_times_and_use_the_gap_after_them():
    window = Window(weekday=1, earliest=time(14, 10), latest=time(17))  # 14:10 -> 14:15
    blocked = [(zurich(2026, 12, 1, 15), zurich(2026, 12, 1, 15, 30))]
    starts = proposals([window], 45, NOW, blocked, days=0)
    assert starts == [
        zurich(2026, 12, 1, 14, 15),
        zurich(2026, 12, 1, 15, 30),
        zurich(2026, 12, 1, 16, 15),
    ]


def test_fr33_no_proposals_in_the_past():
    late = datetime(2026, 12, 1, 14, 30, tzinfo=UTC)  # 15:30 in Zurich
    assert proposals([TUESDAY], 60, late, [], days=0) == [zurich(2026, 12, 1, 15, 45)]


def test_fr33_windows_stay_in_zurich_time_over_the_change_to_summer_time():
    sunday = Window(weekday=6, earliest=time(14), latest=time(15))
    before = utc(2027, 3, 20, 8)  # the clocks go forward on Sunday 28 March 2027
    starts = proposals([sunday], 60, before, [], days=10)
    assert starts == [zurich(2027, 3, 21, 14), zurich(2027, 3, 28, 14)]
    assert [s.hour for s in starts] == [13, 12]  # UTC: 14:00 in winter, 14:00 in summer time


class FakeResponse:
    def __init__(self, status=200, body=b"", location=None, encoding=None, chunk=1024 * 1024):
        self.status_code = status
        self.headers = {"location": location} if location else {}
        if encoding:
            self.headers["content-encoding"] = encoding
        self.is_redirect = location is not None
        self._body = body
        self._chunk = chunk

    def iter_raw(self):  # the bytes as sent, still packed
        for i in range(0, len(self._body), self._chunk):
            yield self._body[i : i + self._chunk]

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


@pytest.fixture
def web(monkeypatch):
    """Fake DNS (``hosts``) and fake answers (``pages``) for busy.fetch. ``connected`` records the
    address each request went to."""

    class Web:
        hosts = {"calendar.example.com": "93.184.216.34", "evil.example.com": "10.0.0.5"}
        pages: dict[str, FakeResponse] = {}
        asked: list[str] = []
        connected: list[str] = []
        lookups = 0

    def getaddrinfo(host, *args, **kwargs):
        Web.lookups += 1
        if host not in Web.hosts:
            raise socket.gaierror("unknown")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (Web.hosts[host], 443))]

    @contextmanager
    def open_(url, address, deadline):
        Web.asked.append(url)
        Web.connected.append(str(address))
        yield Web.pages[url]

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    monkeypatch.setattr(busy, "_open", open_)
    return Web


def test_fetch_reads_a_published_calendar(web):
    web.pages["https://calendar.example.com/a.ics"] = FakeResponse(body=b"BEGIN:VCALENDAR")
    assert busy.fetch("https://calendar.example.com/a.ics") == b"BEGIN:VCALENDAR"


def test_fetch_follows_a_redirect_but_not_into_the_own_network(web):
    web.pages["https://calendar.example.com/a.ics"] = FakeResponse(
        302, location="https://evil.example.com/admin"
    )
    with pytest.raises(busy.SourceError, match="cannot be read"):
        busy.fetch("https://calendar.example.com/a.ics")
    assert web.asked == ["https://calendar.example.com/a.ics"]  # the private host was not asked


def test_fetch_gives_up_after_three_redirects(web):
    for i in range(5):
        web.pages[f"https://calendar.example.com/{i}"] = FakeResponse(302, location=f"/{i + 1}")
    with pytest.raises(busy.SourceError, match="redirects too often"):
        busy.fetch("https://calendar.example.com/0")


def test_fetch_explains_an_error_answer_and_an_unknown_host(web):
    web.pages["https://calendar.example.com/gone.ics"] = FakeResponse(404)
    with pytest.raises(busy.SourceError, match="answered 404"):
        busy.fetch("https://calendar.example.com/gone.ics")
    with pytest.raises(busy.SourceError, match="not found"):
        busy.fetch("https://nowhere.example.com/a.ics")


def test_fetch_stops_reading_a_calendar_over_5_mb(web):
    web.pages["https://calendar.example.com/big.ics"] = FakeResponse(body=b"x" * (6 * 1024 * 1024))
    with pytest.raises(busy.SourceError, match="too large"):
        busy.fetch("https://calendar.example.com/big.ics")


def test_a_host_name_that_cannot_be_encoded_is_a_message_not_a_crash():
    """Review: getaddrinfo raises UnicodeEncodeError for a label over 63 characters."""
    with pytest.raises(busy.SourceError, match="not found"):
        busy._check_host("https://" + "a" * 70 + ".com/x.ics")


def test_any_unexpected_error_while_fetching_becomes_a_message(web, monkeypatch, caplog):
    secret = "https://calendar.example.com/owa/calendar/s3cr3t-token/calendar.ics"

    def broken(*args, **kwargs):
        raise busy.httpcore.UnsupportedProtocol(f"bad {secret}")  # no network error

    monkeypatch.setattr(busy, "_open", broken)
    with caplog.at_level(logging.WARNING), pytest.raises(busy.SourceError, match="cannot be read"):
        busy.fetch(secret)
    # The link gives read access to the calendar: never in the logs (review of PR #14 by CS 2).
    assert "s3cr3t-token" not in caplog.text
    assert "UnsupportedProtocol" in caplog.text


# --- Review of PR #14 by CS 2 --------------------------------------------------------------------


def test_the_request_goes_to_the_checked_address_dns_rebinding(web, monkeypatch):
    """DNS rebinding: a DNS server that answers with a public address for the check and with an
    internal one for the connection. The connection goes to the checked address, and the name is
    looked up only once per hop."""
    answers = iter(["93.184.216.34", "169.254.169.254"])

    def getaddrinfo(host, *args, **kwargs):
        web.lookups += 1
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (next(answers), 443))]

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    web.pages["https://calendar.example.com/a.ics"] = FakeResponse(body=b"BEGIN:VCALENDAR")
    assert busy.fetch("https://calendar.example.com/a.ics") == b"BEGIN:VCALENDAR"
    assert web.connected == ["93.184.216.34"]
    assert web.lookups == 1


def test_a_pinned_request_keeps_the_name_for_tls_and_the_host_header():
    url = "https://outlook.office365.com/owa/calendar/x/reachcalendar.ics?a=1"
    target, headers, extensions = busy.pinned(url, ipaddress.ip_address("52.97.1.2"))
    assert target == "https://52.97.1.2/owa/calendar/x/reachcalendar.ics?a=1"
    assert headers["Host"] == "outlook.office365.com"
    assert extensions == {"sni_hostname": "outlook.office365.com"}
    target, _, _ = busy.pinned(url, ipaddress.ip_address("2603:1026::1"))
    assert target.startswith("https://[2603:1026::1]/owa/")


def test_ipv4_is_preferred(monkeypatch):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **k: [
            (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("2603:1026::1", 443, 0, 0)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("52.97.1.2", 443)),
        ],
    )
    assert str(busy._check_host("https://outlook.office365.com/x.ics")) == "52.97.1.2"


def test_fetch_gives_up_on_a_server_that_sends_drop_by_drop(web, monkeypatch):
    """httpx's timeout counts per read; a server that sends a byte every few seconds would keep
    the tick busy. 10 seconds for all hops together (busy.FETCH_SECONDS)."""
    ticks = iter(range(0, 1000, 15))  # every call to the clock is 15 seconds later
    monkeypatch.setattr(busy.clock, "monotonic", lambda: next(ticks))
    web.pages["https://calendar.example.com/slow.ics"] = FakeResponse(body=b"x" * (3 * 1024 * 1024))
    with pytest.raises(busy.SourceError, match="too slow"):
        busy.fetch("https://calendar.example.com/slow.ics")


@pytest.mark.parametrize("freq", ["SECONDLY", "MINUTELY"])
def test_events_that_repeat_every_second_or_minute_are_refused(freq):
    """One event of 1 KB with FREQ=SECONDLY would be 2.4 million events in four weeks."""
    with pytest.raises(busy.SourceError, match="every minute or second"):
        parse_busy(
            ics(f"DTSTART:20261202T130000Z\r\nDTEND:20261202T130001Z\r\nRRULE:FREQ={freq}\r\n"),
            NOW,
            END,
        )


def test_a_calendar_with_too_many_busy_times_is_cut_off_quickly(monkeypatch):
    monkeypatch.setattr(ics_parse, "MAX_BUSY", 50)
    found = parse_busy(
        ics("DTSTART:20261202T130000Z\r\nDTEND:20261202T133000Z\r\nRRULE:FREQ=HOURLY\r\n"),
        NOW,
        END,
    )
    assert len(found) == 50
    assert found[0] == (utc(2026, 12, 2, 13), utc(2026, 12, 2, 13, 30))


def test_free_events_count_towards_the_limit_of_events(monkeypatch):
    """Free events are not stored, but expanding them takes time as well."""
    monkeypatch.setattr(ics_parse, "MAX_EVENTS", 30)
    found = parse_busy(
        ics(
            "DTSTART:20261202T000000Z\r\nDTEND:20261202T000100Z\r\nRRULE:FREQ=HOURLY\r\n"
            "TRANSP:TRANSPARENT\r\n",
            "DTSTART:20261220T130000Z\r\nDTEND:20261220T140000Z\r\n",
        ),
        NOW,
        END,
    )
    assert found == []  # cut off after 30 free events, before the busy one on 20 December


def test_reading_a_calendar_stops_after_5_seconds(monkeypatch):
    monkeypatch.setattr(ics_parse, "PARSE_SECONDS", -1)
    with pytest.raises(busy.SourceError, match="too long"):
        parse_busy(ics("DTSTART:20261202T130000Z\r\nDTEND:20261202T140000Z\r\n"), NOW, END)


def test_events_after_the_four_weeks_do_not_stop_earlier_all_day_events():
    """Reading stops at the first event after the four weeks, with a day of margin for all-day
    dates, which the library sorts as floating times."""
    found = parse_busy(
        ics(
            "DTSTART:20261228T233000Z\r\nDTEND:20261229T000000Z\r\n",  # after the end
            # 29 December in Zurich starts at 23:00 UTC the day before, so before the end;
            # the library sorts it as 29 December 00:00, after the event above
            "DTSTART;VALUE=DATE:20261229\r\nDTEND;VALUE=DATE:20261230\r\n",
        ),
        NOW,
        utc(2026, 12, 28, 23, 15),
    )
    assert found == [(utc(2026, 12, 28, 23), utc(2026, 12, 28, 23, 15))]


# --- Review of PR #14 by CS 2, second round -------------------------------------------------


def test_an_hourly_event_since_year_1_is_refused_at_once():
    """The library computes every repetition from DTSTART on, before the first one in the four
    weeks comes out: 17 million for this one event (17 s, measured by CS 2). The estimate from the
    rule refuses it before anything is expanded: 0.1 ms of processor time, where counting the
    repetitions one by one up to MAX_OCCURRENCES would take 0.1 s."""
    hourly = ics("DTSTART:00010101T080000\r\nDTEND:00010101T090000\r\nRRULE:FREQ=HOURLY\r\n")
    with pytest.raises(busy.SourceError, match="repeat too often"):
        parse_busy(hourly, NOW, END)
    # The smallest of three: the first call or a garbage collection may fall into one
    assert min(processor_seconds(hourly, refused="repeat too often") for _ in range(3)) < 0.01


def test_every_minute_through_by_rules_is_refused():
    """FREQ=DAILY with BYHOUR=0..23 and BYMINUTE=0..59 repeats every minute and passed the check
    of FREQ alone."""
    hours, minutes = ",".join(map(str, range(24))), ",".join(map(str, range(60)))
    with pytest.raises(busy.SourceError, match="repeat too often"):
        parse_busy(
            ics(
                "DTSTART:20200101T000000Z\r\nDTEND:20200101T000100Z\r\n"
                f"RRULE:FREQ=DAILY;BYHOUR={hours};BYMINUTE={minutes}\r\n"
            ),
            NOW,
            END,
        )


def test_many_daily_events_since_year_1_add_up():
    event = "DTSTART:00010101T080000\r\nDTEND:00010101T090000\r\nRRULE:FREQ=DAILY\r\n"
    with pytest.raises(busy.SourceError, match="repeat too often"):
        parse_busy(ics(*[event] * 20), NOW, END)


def test_thousands_of_extra_dates_count_as_well():
    dates = ",".join(f"2026{m:02d}{d:02d}T080000Z" for m in range(1, 13) for d in range(1, 29))
    event = f"DTSTART:20260101T080000Z\r\nDTEND:20260101T090000Z\r\nRDATE:{dates}\r\n"
    # 400 x 336 extra dates: over MAX_VALUES already before the library reads them (fifth round)
    with pytest.raises(busy.SourceError, match="too large"):
        parse_busy(ics(*[event] * 400), NOW, END)
    weekly = "RRULE:FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR,SA,SU\r\n"
    since_1800 = f"DTSTART:18000101T080000Z\r\nDTEND:18000101T090000Z\r\n{weekly}"
    with pytest.raises(busy.SourceError, match="repeat too often"):  # dates and rules together
        parse_busy(ics(*[event] * 200, since_1800), NOW, END)


@pytest.mark.parametrize(
    "rule",
    [
        "DTSTART:19900101T080000Z\r\nDTEND:19900101T083000Z\r\nRRULE:FREQ=DAILY\r\n",
        "DTSTART:20150105T080000Z\r\nDTEND:20150105T090000Z\r\n"
        "RRULE:FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR\r\n",
        "DTSTART:00010101T080000\r\nDTEND:00010101T090000\r\nRRULE:FREQ=HOURLY;COUNT=10\r\n",
        "DTSTART:00010101T080000\r\nDTEND:00010101T090000\r\n"
        "RRULE:FREQ=HOURLY;UNTIL=00020101T000000\r\n",
    ],
    ids=["daily since 1990", "weekdays since 2015", "COUNT", "UNTIL"],
)
def test_real_calendars_are_still_read(rule):
    """Ordinary series, and long ones that end early (COUNT, UNTIL), stay well under the limit."""
    parse_busy(ics(rule), NOW, END)


# --- Review of PR #14 by CS 2, third round --------------------------------------------------


def zone(tzid: str, offset: str, rule: str = "FREQ=YEARLY;BYMONTH=10;BYDAY=-1SU") -> str:
    """A time zone as the calendar defines it, with one rule (Outlook writes it like this)."""
    return (
        f"BEGIN:VTIMEZONE\r\nTZID:{tzid}\r\nBEGIN:STANDARD\r\nDTSTART:16010101T030000\r\n"
        f"TZOFFSETFROM:{offset}\r\nTZOFFSETTO:{offset}\r\nRRULE:{rule}\r\nEND:STANDARD\r\n"
        "END:VTIMEZONE\r\n"
    )


def ics_in_zone(zone_text: str, *events: str) -> bytes:
    return ics(*events).replace(b"PRODID:test\r\n", f"PRODID:test\r\n{zone_text}".encode())


def test_a_time_zone_that_repeats_hourly_since_1500_is_refused_at_once():
    """The rules of a time zone are expanded when a time in it is converted, from their DTSTART
    on; they count towards the limit like the rules of events (blocker of the third round)."""
    evil = zone("Evil", "+0100", "FREQ=HOURLY").replace("16010101", "15000101")
    calendar = ics_in_zone(
        evil, "DTSTART;TZID=Evil:20261202T140000\r\nDTEND;TZID=Evil:20261202T150000\r\n"
    )
    with pytest.raises(busy.SourceError, match="repeat too often"):
        parse_busy(calendar, NOW, END)
    # As at once as the event since year 1 above
    assert min(processor_seconds(calendar, refused="repeat too often") for _ in range(3)) < 0.01


def test_a_time_zone_that_repeats_every_minute_is_refused():
    with pytest.raises(busy.SourceError, match="every minute"):
        parse_busy(
            ics_in_zone(
                zone("Evil", "+0100", "FREQ=MINUTELY"),
                "DTSTART:20261202T130000Z\r\nDTEND:20261202T140000Z\r\n",
            ),
            NOW,
            END,
        )


def test_each_calendar_uses_its_own_time_zones():
    """The library caches a calendar's time zone for the whole process under its name and kept
    the first one: the second calendar's 14:00 was read with the first calendar's offset. Now
    each calendar is read in a process of its own."""
    name = "Sankt Ready Test Zone"
    event = f"DTSTART;TZID={name}:20261202T140000\r\nDTEND;TZID={name}:20261202T150000\r\n"
    first = parse_busy(ics_in_zone(zone(name, "+0100"), event), NOW, END)
    second = parse_busy(ics_in_zone(zone(name, "+0300"), event), NOW, END)
    assert first == [(utc(2026, 12, 2, 13), utc(2026, 12, 2, 14))]
    assert second == [(utc(2026, 12, 2, 11), utc(2026, 12, 2, 12))]


def test_a_refused_calendar_leaves_no_time_zone_behind():
    """A time zone read from a refused calendar must not be used for the next one."""
    name = "Sankt Ready Leak Zone"
    event = f"DTSTART;TZID={name}:20261202T140000\r\nDTEND;TZID={name}:20261202T150000\r\n"
    with pytest.raises(busy.SourceError):
        parse_busy(
            ics_in_zone(zone(name, "+0500", "FREQ=HOURLY"), event, "RRULE:FREQ=SECONDLY\r\n"),
            NOW,
            END,
        )
    found = parse_busy(ics_in_zone(zone(name, "+0100"), event), NOW, END)
    assert found == [(utc(2026, 12, 2, 13), utc(2026, 12, 2, 14))]


@pytest.mark.parametrize("count", ["-99999999999", "abc"])
def test_a_broken_rule_is_a_message_not_a_500(count):
    with pytest.raises(busy.SourceError, match="does not lead to a calendar"):
        parse_busy(
            ics(
                "DTSTART:20261202T130000Z\r\nDTEND:20261202T140000Z\r\n"
                f"RRULE:FREQ=DAILY;COUNT={count}\r\n"
            ),
            NOW,
            END,
        )


def test_fr33_overlapping_windows_on_one_day_give_no_proposal_twice():
    """Two windows on Tuesday, 14-17 and 15-18: each start once, none overlapping another."""
    second = Window(weekday=1, earliest=time(15), latest=time(18))
    starts = proposals([TUESDAY, second], 60, NOW, [], days=0)
    assert starts == [zurich(2026, 12, 1, h) for h in (14, 15, 16, 17)]


def test_fetch_waits_for_the_server_only_as_long_as_is_left(web, monkeypatch):
    """The 10 seconds (20 before #32) hold for all hops together: each ends at the same deadline,
    and a redirect after the time is up is not followed (third and sixth round)."""
    deadlines: list[float] = []
    now = iter([0, 0, 8, 12])  # the deadline is set at 0; hops start at 0, 8 and 12 s
    monkeypatch.setattr(busy.clock, "monotonic", lambda: next(now))

    @contextmanager
    def open_(url, address, deadline):
        deadlines.append(deadline)
        yield FakeResponse(302, location="https://calendar.example.com/next.ics")

    monkeypatch.setattr(busy, "_open", open_)
    with pytest.raises(busy.SourceError, match="too slow"):
        busy.fetch("https://calendar.example.com/a.ics")
    assert deadlines == [10, 10]


# --- Review of PR #14 by CS 2, fourth round -------------------------------------------------


def test_a_rule_that_never_matches_is_stopped_by_the_hard_limit(monkeypatch):
    """30 February: the estimate counts periods, so it passed, and the library searched day by day
    until the year 9999 without ever returning, so the 5 seconds never got a turn. The process of
    its own is ended after HARD_SECONDS (here 1 second instead of 11)."""
    monkeypatch.setattr(ics_parse, "HARD_SECONDS", 1)
    never = (
        "DTSTART:20261201T080000Z\r\nDTEND:20261201T090000Z\r\n"
        "RRULE:FREQ=DAILY;BYMONTH=2;BYMONTHDAY=30\r\n"
    )
    started = busy.clock.monotonic()
    with pytest.raises(busy.SourceError, match="too long"):
        parse_busy(ics(*[never] * 10), NOW, END)  # each one searches until the year 9999
    # Ending it is wall time: 1.5 s (HARD_SECONDS and half a second to end it), plus the start of
    # the process, which took up to 4 s with every core busy. Waited for instead of ended, the ten
    # take far longer than 6 s (11 to 15 s on the laptop of CS 1, 21.6 s at CS 2, review of #45).
    assert busy.clock.monotonic() - started < 6


def weekly_series(count: int, since: int, tzid: str) -> list[str]:
    """Weekly series at 08:00 since 5 January of ``since``, on the five weekdays in turn."""
    return [
        f"DTSTART;TZID={tzid}:{since}0105T080000\r\nDTEND;TZID={tzid}:{since}0105T083000\r\n"
        f"RRULE:FREQ=WEEKLY;BYDAY={['MO', 'TU', 'WE', 'TH', 'FR'][i % 5]}\r\n"
        for i in range(count)
    ]


def outlook_series(count: int, since: int, name: str = "W. Europe Standard Time") -> bytes:
    """Weekly series at 08:00 in Outlook's own time zone (Windows name, rules from 1601)."""
    tzid = f'"{name}"' if any(c in name for c in ":;,") else name
    zone_text = (
        f"BEGIN:VTIMEZONE\r\nTZID:{name}\r\n"
        "BEGIN:STANDARD\r\nDTSTART:16010101T030000\r\nTZOFFSETFROM:+0200\r\nTZOFFSETTO:+0100\r\n"
        "RRULE:FREQ=YEARLY;INTERVAL=1;BYDAY=-1SU;BYMONTH=10\r\nEND:STANDARD\r\n"
        "BEGIN:DAYLIGHT\r\nDTSTART:16010101T020000\r\nTZOFFSETFROM:+0100\r\nTZOFFSETTO:+0200\r\n"
        "RRULE:FREQ=YEARLY;INTERVAL=1;BYDAY=-1SU;BYMONTH=3\r\nEND:DAYLIGHT\r\nEND:VTIMEZONE\r\n"
    )
    return ics_in_zone(zone_text, *weekly_series(count, since, tzid))


@pytest.mark.parametrize(
    "name",
    [
        "W. Europe Standard Time",
        # Fifth round: names that are not Windows names, read by their rules
        "Customized Time Zone",
        "(UTC+01:00) Amsterdam, Berlin, Bern, Rom, Stockholm, Wien",
    ],
)
def test_outlook_series_are_read_quickly_with_the_right_times(name):
    """Outlook's own time zone made every series expensive: 40 weekly series since 2010 were
    refused after 5 seconds. Its rules are those of Europe/Zurich, so it is read as that zone
    (KNOWN_RULES); a Windows name would also be read as the zone it stands for (Europe/Berlin).

    So the series cost as much processor time as the same series in Europe/Zurich (Google,
    Apple): measured factor 1.0, 0.94 to 1.10 with every core busy. Read by the rules from 1970
    (KNOWN_RULES left out) they cost 10 times as much, by the rules from 1601 (the code before
    the fourth round) 50 times: 40 series took 46 s instead of 0.9 s."""
    # 10, not 40: with every core busy, 40 reached PARSE_SECONDS (8 s, where reading stops; the
    # process itself is ended after HARD_SECONDS, 11 s)
    calendar = outlook_series(10, 2010, name)
    found = parse_busy(calendar, NOW, END)  # in a process of its own, as in the app
    # 08:00 in Zurich is 07:00 UTC in winter; Tuesday 1 December at 08:00 is already past (NOW)
    assert found[0] == (utc(2026, 12, 2, 7), utc(2026, 12, 2, 7, 30))
    assert len(found) == 10 * 4  # each series once a week, four weeks
    same_in_zurich = ics(*weekly_series(10, 2010, "Europe/Zurich"))
    # Alternately, the smallest of three: another process may slow either down for a moment
    runs = [(processor_seconds(calendar), processor_seconds(same_in_zurich)) for _ in range(3)]
    assert min(outlook for outlook, _ in runs) < 3 * min(zurich for _, zurich in runs)
    # And on its own, in processor time, which does not depend on the load (review of #45 by CS 2):
    # the ratio does not see both getting slower alike. 0.2 to 0.3 s today; on the 0.25 vCPU of
    # Azure 40 such series take 4.5 s already (ics_parse.PARSE_SECONDS).
    assert min(outlook for outlook, _ in runs) < 1.0


SYDNEY_FROM_1601 = (
    "BEGIN:VTIMEZONE\r\nTZID:AUS Eastern Standard Time\r\n"
    "BEGIN:STANDARD\r\nDTSTART:16010101T030000\r\nTZOFFSETFROM:+1100\r\nTZOFFSETTO:+1000\r\n"
    "RRULE:FREQ=YEARLY;INTERVAL=1;BYDAY=1SU;BYMONTH=4\r\nEND:STANDARD\r\n"
    "BEGIN:DAYLIGHT\r\nDTSTART:16010101T020000\r\nTZOFFSETFROM:+1000\r\nTZOFFSETTO:+1100\r\n"
    "RRULE:FREQ=YEARLY;INTERVAL=1;BYDAY=1SU;BYMONTH=10\r\nEND:DAYLIGHT\r\nEND:VTIMEZONE\r\n"
)


def test_a_time_zone_of_its_own_is_read_as_fast_as_a_named_one():
    """Review of #45 by CS 2: a zone that is neither a Windows name nor in KNOWN_RULES (here
    Sydney's rules under the name Outlook shows) was read by the library's own conversion, which
    goes through the changes since 1970 for every comparison: 40 weekly series took 9.6 s, more
    than PARSE_SECONDS. In Outlook's shape it is made from its rules as a zoneinfo zone
    (ics_parse._zone_of_rules), with the cost and the times of the same series in
    Australia/Sydney. Without that, it cost ten times as much (counter-check)."""
    name = "(UTC+10:00) Canberra, Melbourne, Sydney"
    zone = SYDNEY_FROM_1601.replace("AUS Eastern Standard Time", name)
    calendar = ics_in_zone(zone, *weekly_series(10, 2010, f'"{name}"'))
    same_in_sydney = ics(*weekly_series(10, 2010, "Australia/Sydney"))
    found = parse_busy(calendar, NOW, END)
    assert found == parse_busy(same_in_sydney, NOW, END)
    # 08:00 in Sydney in summer (+11) is 21:00 UTC the day before
    assert found[0] == (utc(2026, 12, 1, 21), utc(2026, 12, 1, 21, 30))
    runs = [(processor_seconds(calendar), processor_seconds(same_in_sydney)) for _ in range(3)]
    assert min(own for own, _ in runs) < 3 * min(sydney for _, sydney in runs)
    assert min(own for own, _ in runs) < 1.0


# An Outlook from before 2022 still gives Fiji summer time from November to January; tzdata has
# had none for Fiji since then.
FIJI_BEFORE_2022 = (
    "BEGIN:VTIMEZONE\r\nTZID:Fiji Standard Time\r\n"
    "BEGIN:STANDARD\r\nDTSTART:16010101T030000\r\nTZOFFSETFROM:+1300\r\nTZOFFSETTO:+1200\r\n"
    "RRULE:FREQ=YEARLY;INTERVAL=1;BYDAY=3SU;BYMONTH=1\r\nEND:STANDARD\r\n"
    "BEGIN:DAYLIGHT\r\nDTSTART:16010101T020000\r\nTZOFFSETFROM:+1200\r\nTZOFFSETTO:+1300\r\n"
    "RRULE:FREQ=YEARLY;INTERVAL=1;BYDAY=2SU;BYMONTH=11\r\nEND:DAYLIGHT\r\nEND:VTIMEZONE\r\n"
)


def test_a_windows_name_is_read_as_the_zone_it_stands_for():
    """Review of #45 by CS 2: the lookup of the Windows names (ics_parse._windows_zones) was
    untested, since "W. Europe Standard Time" is found by its rules (KNOWN_RULES) as well. By its
    Windows name a zone is read as tzdata has it, not as the calendar defines it: Fiji without
    the summer time an older Outlook still writes, which put every busy time in December an hour
    early. Without the lookup, the times are those of its own rules (counter-check)."""
    found = parse_busy(
        ics_in_zone(FIJI_BEFORE_2022, *weekly_series(10, 2010, "Fiji Standard Time")), NOW, END
    )
    assert found == parse_busy(ics(*weekly_series(10, 2010, "Pacific/Fiji")), NOW, END)
    # 08:00 in Fiji (+12) is 20:00 UTC the day before; by its own rules (+13) it would be 19:00
    assert found[0] == (utc(2026, 12, 1, 20), utc(2026, 12, 1, 20, 30))
    own_rules = FIJI_BEFORE_2022.replace("Fiji Standard Time", "Customized Time Zone")
    by_own_rules = parse_busy(
        ics_in_zone(own_rules, *weekly_series(10, 2010, "Customized Time Zone")), NOW, END
    )
    assert by_own_rules[0] == (utc(2026, 12, 1, 19), utc(2026, 12, 1, 19, 30))


def vtimezone(
    standard: tuple[str, str, str],
    daylight: tuple[str, str, str],
    more: str = "",
    winter_from: str | None = None,
):
    """A VTIMEZONE as the library reads it, from (offset, RRULE, local time of the change) of its
    STANDARD and DAYLIGHT; each changes from the other's offset, unless ``winter_from``."""
    (winter, winter_rule, winter_at), (summer, summer_rule, summer_at) = standard, daylight
    text = (
        "BEGIN:VCALENDAR\r\nBEGIN:VTIMEZONE\r\nTZID:Rules of its own\r\n"
        f"BEGIN:STANDARD\r\nDTSTART:19700101T{winter_at}\r\n"
        f"TZOFFSETFROM:{winter_from or summer}\r\n"
        f"TZOFFSETTO:{winter}\r\nRRULE:{winter_rule}\r\nEND:STANDARD\r\n"
        f"BEGIN:DAYLIGHT\r\nDTSTART:19700101T{summer_at}\r\nTZOFFSETFROM:{winter}\r\n"
        f"TZOFFSETTO:{summer}\r\nRRULE:{summer_rule}\r\nEND:DAYLIGHT\r\n"
        f"{more}END:VTIMEZONE\r\nEND:VCALENDAR\r\n"
    )
    return Calendar.from_ical(text).walk("VTIMEZONE")[0]


YEARLY = "FREQ=YEARLY;INTERVAL=1;"
SYDNEY_RULES = (
    ("+1000", YEARLY + "BYDAY=1SU;BYMONTH=4", "030000"),
    ("+1100", YEARLY + "BYDAY=1SU;BYMONTH=10", "020000"),
)


@pytest.mark.parametrize(
    ("standard", "daylight"),
    [
        SYDNEY_RULES,
        (
            ("-0330", YEARLY + "BYDAY=1SU;BYMONTH=11", "020000"),
            ("-0230", YEARLY + "BYDAY=2SU;BYMONTH=3", "020000"),
        ),
        (
            ("+1030", "FREQ=YEARLY;BYDAY=1SU;BYMONTH=4", "020000"),
            ("+1100", "FREQ=YEARLY;BYDAY=1SU;BYMONTH=10", "020000"),
        ),
        (
            ("+0000", YEARLY + "BYDAY=-1SU;BYMONTH=10", "020000"),
            ("+0100", YEARLY + "BYDAY=-1SU;BYMONTH=3", "010000"),
        ),
        (
            ("-0400", YEARLY + "BYDAY=4SA;BYMONTH=4", "230000"),
            ("-0300", YEARLY + "BYDAY=+1SA;BYMONTH=9", "233000"),
        ),
        (
            ("+0530", YEARLY + "BYDAY=3WE;BYMONTH=2", "011530"),
            ("+0630", YEARLY + "BYDAY=-1FR;BYMONTH=8", "004500"),
        ),
    ],
    ids=["Sydney", "Newfoundland", "half an hour", "last Sunday", "Saturday", "seconds"],
)
def test_a_zone_made_from_its_rules_has_the_times_the_library_reads(standard, daylight):
    """The zone of _zone_of_rules against the library's own reading of the same VTIMEZONE for a
    year, in local time (both readings of the hour that comes twice) and from UTC: every 15
    minutes from the day before a change to the day after it, every 3 hours in between. Not in
    the hour skipped in spring: there the zone reads a time as before the change, as a named zone
    does (Australia/Sydney), the library's own reading as after it."""
    component = vtimezone(standard, daylight)
    made, read = ics_parse._zone_of_rules(component), ZONEINFO().create_timezone(component)
    assert isinstance(made, ics_parse.ZoneInfo)
    days = [datetime(2026, 1, 1) + timedelta(days=n) for n in range(366)]
    offsets = [day.replace(tzinfo=made).utcoffset() for day in days]
    near = {n + k for n in range(365) if offsets[n] != offsets[n + 1] for k in (-1, 0, 1)}
    assert len(near) == 6  # two changes, each with the day before and after
    for n, day in enumerate(days[:-1]):
        for quarter in range(0, 96, 1 if n in near else 12):
            moment = day + timedelta(minutes=15 * quarter)
            exists = moment.replace(tzinfo=made).astimezone(UTC).astimezone(made)
            if exists.replace(tzinfo=None) == moment:
                for fold in (0, 1):
                    assert (
                        moment.replace(tzinfo=made, fold=fold).utcoffset()
                        == moment.replace(tzinfo=read, fold=fold).utcoffset()
                    ), moment
            instant = moment.replace(tzinfo=UTC)
            local = instant.astimezone(made).replace(tzinfo=None)
            assert local == instant.astimezone(read).replace(tzinfo=None), instant


LAST_SUNDAY_OF_OCTOBER = YEARLY + "BYDAY=-1SU;BYMONTH=10"


@pytest.mark.parametrize(
    ("standard_rule", "at", "more"),
    [
        (YEARLY + "BYMONTHDAY=21;BYMONTH=9", "030000", ""),  # a date, not a weekday (Iran)
        (YEARLY + "BYDAY=-2SU;BYMONTH=10", "030000", ""),  # POSIX knows only the last
        (YEARLY + "BYDAY=5SU;BYMONTH=10", "030000", ""),  # not every October has a fifth
        (LAST_SUNDAY_OF_OCTOBER + ";UNTIL=20300101T000000Z", "030000", ""),
        (LAST_SUNDAY_OF_OCTOBER + ";COUNT=99", "030000", ""),
        (YEARLY + "BYDAY=-1SU;BYMONTH=10,11", "030000", ""),
        (LAST_SUNDAY_OF_OCTOBER + ";BYHOUR=3", "030000", ""),
        ("FREQ=YEARLY;INTERVAL=2;BYDAY=-1SU;BYMONTH=10", "030000", ""),
        ("FREQ=DAILY;BYDAY=-1SU;BYMONTH=10", "030000", ""),  # yearly only
        (LAST_SUNDAY_OF_OCTOBER, "030000Z", ""),  # the change in UTC, not in local time
        # The same day as the change to summer time: POSIX would take summer time all year, the
        # library standard time (review of #45 by CS 2)
        (YEARLY + "BYDAY=-1SU;BYMONTH=3", "030000", ""),
        (
            LAST_SUNDAY_OF_OCTOBER,
            "030000",
            "BEGIN:STANDARD\r\nDTSTART:19500101T000000\r\nTZOFFSETFROM:+0100\r\n"
            "TZOFFSETTO:+0100\r\nEND:STANDARD\r\n",
        ),
        (
            LAST_SUNDAY_OF_OCTOBER,
            "030000",
            "BEGIN:DAYLIGHT\r\nDTSTART:19500402T020000\r\nTZOFFSETFROM:+0100\r\n"
            "TZOFFSETTO:+0200\r\nRRULE:FREQ=YEARLY;BYDAY=1SU;BYMONTH=4;UNTIL=19600101T000000Z\r\n"
            "END:DAYLIGHT\r\n",
        ),
    ],
    ids=[
        "date",
        "-2SU",
        "5SU",
        "UNTIL",
        "COUNT",
        "two months",
        "BYHOUR",
        "every two years",
        "daily",
        "in UTC",
        "same month",
        "second STANDARD",
        "second DAYLIGHT",
    ],
)
def test_a_zone_in_another_shape_is_left_to_the_library(standard_rule, at, more):
    """Only Outlook's shape is made by _zone_of_rules; anything else POSIX cannot say, or says
    differently, is read by the library as before (from 1970, prepare)."""
    component = vtimezone(
        ("+0100", standard_rule, at), ("+0200", YEARLY + "BYDAY=-1SU;BYMONTH=3", "020000"), more
    )
    assert ics_parse._zone_of_rules(component) is None


def test_a_zone_whose_offsets_do_not_meet_is_left_to_the_library():
    """The STANDARD changes from +0300, but the DAYLIGHT to +0200: no zone POSIX can write."""
    component = vtimezone(
        ("+0100", LAST_SUNDAY_OF_OCTOBER, "030000"),
        ("+0200", YEARLY + "BYDAY=-1SU;BYMONTH=3", "020000"),
        winter_from="+0300",
    )
    assert ics_parse._zone_of_rules(component) is None


def test_in_the_hour_skipped_in_spring_a_zone_of_its_own_reads_like_a_named_one():
    """Review of #45 by CS 2: the comparison above leaves this hour out. In it the zone of
    _zone_of_rules reads a time as before the change, like Australia/Sydney; the library's own
    reading took it as after the change."""
    component = vtimezone(*SYDNEY_RULES)
    made, read = ics_parse._zone_of_rules(component), ZONEINFO().create_timezone(component)
    for minutes in (0, 15, 30, 45):
        skipped = datetime(2026, 10, 4, 2, minutes)  # 02:00 becomes 03:00 in Sydney that day
        for fold in (0, 1):
            assert (
                skipped.replace(tzinfo=made, fold=fold).utcoffset()
                == skipped.replace(tzinfo=ZoneInfo("Australia/Sydney"), fold=fold).utcoffset()
            )
        assert skipped.replace(tzinfo=made).utcoffset() == timedelta(hours=10)
        assert skipped.replace(tzinfo=read).utcoffset() == timedelta(hours=11)


def test_a_zone_that_zoneinfo_refuses_is_left_to_the_library(monkeypatch):
    """Review of #45 by CS 2: should zoneinfo ever refuse a rule (no such rule is known today),
    the library reads the zone, instead of the whole calendar failing as no calendar."""

    def refused(name: str, rule: str):
        raise ValueError("Malformed transition rule in TZ string")

    monkeypatch.setattr(ics_parse, "_rule_zone", refused)
    zone = ics_parse._Zones().create_timezone(vtimezone(*SYDNEY_RULES))
    assert not isinstance(zone, ZoneInfo)
    assert datetime(2026, 12, 2, 8, tzinfo=zone).utcoffset() == timedelta(hours=11)


NEVER_MOVES_ON = (
    "BEGIN:VTIMEZONE\r\nTZID:Customized Time Zone\r\n"
    "BEGIN:STANDARD\r\nDTSTART:16010101T030000\r\nTZOFFSETFROM:+0200\r\nTZOFFSETTO:+0100\r\n"
    "RRULE:FREQ=YEARLY;INTERVAL=0;BYDAY=1SU;BYMONTH=4\r\nEND:STANDARD\r\n"
    "BEGIN:DAYLIGHT\r\nDTSTART:16010101T020000\r\nTZOFFSETFROM:+0100\r\nTZOFFSETTO:+0200\r\n"
    "RRULE:FREQ=YEARLY;INTERVAL=1;BYDAY=1SU;BYMONTH=10\r\nEND:DAYLIGHT\r\nEND:VTIMEZONE\r\n"
)


@pytest.mark.parametrize(
    "calendar",
    [
        ics_in_zone(
            NEVER_MOVES_ON,
            "DTSTART;TZID=Customized Time Zone:20261202T080000\r\n"
            "DTEND;TZID=Customized Time Zone:20261202T090000\r\n",
        ),
        ics(
            "DTSTART:20261202T080000Z\r\nDTEND:20261202T090000Z\r\nRRULE:FREQ=DAILY;INTERVAL=0\r\n"
        ),
    ],
    ids=["time zone", "event"],
)
def test_a_rule_that_never_moves_on_is_refused(calendar):
    """Review of #45 by CS 2: INTERVAL=0 in a time zone made the library search forever; only
    HARD_SECONDS ended it, and the process was taken for 11 s. Such a rule is broken and refused
    before anything is read, in a time zone as in an event."""
    with pytest.raises(busy.SourceError, match="does not lead to a calendar"):
        parse_busy(calendar, NOW, END)


def test_another_time_zone_with_rules_since_1601_starts_in_1970():
    """Rules no zone in KNOWN_RULES has (here Australia's, offsets of Sydney): moved to 1970
    instead of 1601, with the same times today. The library expands them only where they are not
    in Outlook's shape; this zone is made by _zone_of_rules (see above)."""
    zone = (
        "BEGIN:VTIMEZONE\r\nTZID:Customized Time Zone\r\n"
        "BEGIN:STANDARD\r\nDTSTART:16010101T030000\r\nTZOFFSETFROM:+1100\r\nTZOFFSETTO:+1000\r\n"
        "RRULE:FREQ=YEARLY;BYDAY=1SU;BYMONTH=4\r\nEND:STANDARD\r\n"
        "BEGIN:DAYLIGHT\r\nDTSTART:16010101T020000\r\nTZOFFSETFROM:+1000\r\nTZOFFSETTO:+1100\r\n"
        "RRULE:FREQ=YEARLY;BYDAY=1SU;BYMONTH=10\r\nEND:DAYLIGHT\r\nEND:VTIMEZONE\r\n"
    )
    prepared = ics_parse.prepare(ics_in_zone(zone)).decode()
    assert "DTSTART:19700101T030000" in prepared and "1601" not in prepared
    event = (
        "DTSTART;TZID=Customized Time Zone:20261202T080000\r\n"
        "DTEND;TZID=Customized Time Zone:20261202T090000\r\n"
    )
    found = parse_busy(ics_in_zone(zone, event), NOW, END)
    assert found == [(utc(2026, 12, 1, 21), utc(2026, 12, 1, 22))]  # summer time there: +11


# --- Fifth round: memory -----------------------------------------------------------------------


def test_only_what_busy_times_need_is_read():
    """Titles, descriptions and categories are dropped before the library reads the calendar: a
    CATEGORIES line of nothing but commas took 1.3 GB, now it is never parsed."""
    commas = "CATEGORIES:" + "," * (4 * 1024 * 1024) + "\r\n"
    event = (
        f"DTSTART:20261202T130000Z\r\nDTEND:20261202T140000Z\r\nSUMMARY:Secret\r\n{commas}"
        "DESCRIPTION:Line one\r\n folded on\r\nATTENDEE;CN=Anna:mailto:anna@example.com\r\n"
    )
    prepared = ics_parse.prepare(ics(event))
    assert b"Secret" not in prepared and b"CATEGORIES" not in prepared and b"folded" not in prepared
    assert b"anna@example.com" not in prepared and len(prepared) < 200
    assert parse_busy(ics(event), NOW, END) == [(utc(2026, 12, 2, 13), utc(2026, 12, 2, 14))]


def test_too_many_values_lines_or_components_are_refused(monkeypatch):
    dates = ",".join(["20261203T080000Z"] * (ics_parse.MAX_VALUES + 2))  # one comma too many
    event = f"DTSTART:20261202T080000Z\r\nDTEND:20261202T090000Z\r\nEXDATE:{dates}\r\n"
    with pytest.raises(busy.SourceError, match="too large"):
        parse_busy(ics(event), NOW, END)
    monkeypatch.setattr(ics_parse, "MAX_LINES", 10)  # counted before a process starts
    with pytest.raises(busy.SourceError, match="too large"):
        ics_parse.check_size(ics(*["DTSTART:20261202T080000Z\r\n"] * 3))
    monkeypatch.setattr(ics_parse, "MAX_COMPONENTS", 2)
    with pytest.raises(busy.SourceError, match="too large"):
        ics_parse.check_size(ics("", "", ""))
    # In the process, after unfolding: also with parameters or folded (sixth round)
    for begin in ("BEGIN;X=1:VEVENT", "BEGIN\r\n :VEVENT", "begin:vevent"):
        sneaky = ics().replace(b"END:VCALENDAR", f"{begin}\r\nEND:VEVENT\r\n".encode() * 2)
        with pytest.raises(busy.SourceError, match="too large"):
            ics_parse.prepare(sneaky + b"END:VCALENDAR\r\n")
    monkeypatch.setattr(ics_parse, "MAX_VALUES", 3)
    single = "".join(f"EXDATE:2026120{d}T080000Z\r\n" for d in range(1, 5))  # 4 lines, 1 each
    with pytest.raises(busy.SourceError, match="too large"):
        ics_parse.prepare(ics(single))
    with pytest.raises(busy.SourceError, match="too large"):  # commas in a parameter count too
        ics_parse.prepare(ics("DTSTART;X-A=a,b,c,d,e:20261202T080000Z\r\n"))


def test_the_process_drops_the_secrets_and_is_the_first_to_go(monkeypatch):
    """It inherits the environment of the web server; and the kernel ends it before uvicorn.
    Sixth round: a lower priority and a limit of processor time as well."""
    environ = {"SECRET_KEY": "s3cr3t", "DATABASE_URL": "postgresql://u:p@h/db"}
    monkeypatch.setattr(os, "environ", environ)
    niced: list = []
    monkeypatch.setattr(os, "nice", niced.append)
    limits: list = []
    import resource

    monkeypatch.setattr(resource, "setrlimit", lambda kind, value: limits.append((kind, value)))
    ics_parse._fence()
    assert environ == {}
    assert niced == [10]
    assert limits == [
        (resource.RLIMIT_AS, (ics_parse.MEMORY_BYTES,) * 2),
        (resource.RLIMIT_CPU, (ics_parse.CPU_SECONDS, ics_parse.CPU_SECONDS + 1)),
    ]
    # Two of them, uvicorn and the fork server (about 150 MB) fit in the container's 512 MiB.
    assert 2 * ics_parse.MEMORY_BYTES + 150 * 1024**2 < 512 * 1024**2


def test_the_pages_and_the_tick_each_have_one_process():
    """A calendar that takes 8 seconds kept the next ones waiting 16 seconds and then failed them
    with an error, also in the tick (fifth round). Now a page waits one second for its process,
    then gets Busy; the tick has its own."""
    page = ics_parse.SLOTS["page"]
    assert page.acquire(timeout=1)
    try:
        started = busy.clock.monotonic()
        with pytest.raises(ics_parse.Busy):
            parse_busy(ics(), NOW, END)
        assert busy.clock.monotonic() - started < ics_parse.WAIT_SECONDS + 1
        assert parse_busy(ics(), NOW, END, "tick") == []
    finally:
        page.release()


# --- Fifth round: packed answers -------------------------------------------------------------


def test_fetch_asks_for_the_calendar_unpacked():
    address = ipaddress.ip_address("93.184.216.34")
    _, headers, _ = busy.pinned("https://calendar.example.com/a.ics", address)
    assert headers["Accept-Encoding"] == "identity"


def test_fetch_unpacks_a_packed_calendar(web):
    web.pages["https://calendar.example.com/a.ics"] = FakeResponse(
        body=gzip.compress(b"BEGIN:VCALENDAR"), encoding="gzip"
    )
    assert busy.fetch("https://calendar.example.com/a.ics") == b"BEGIN:VCALENDAR"


def test_a_gzip_bomb_is_never_unpacked_beyond_5_mb(web, monkeypatch):
    """256 MB of zeros are 261 KB packed; httpx unpacked 64 KiB of them to 67 MB at once, in the
    web server (fifth round). Now at most MAX_BYTES + 1 come out."""
    bomb = gzip.compress(b"\0" * (256 * 1024 * 1024), compresslevel=9)
    web.pages["https://calendar.example.com/bomb.ics"] = FakeResponse(
        body=bomb, encoding="gzip", chunk=64 * 1024
    )
    largest: list[int] = []
    real = busy.zlib.decompressobj

    class Watched:
        def __init__(self, *args):
            self._inner = real(*args)

        def decompress(self, data, max_length=0):
            out = self._inner.decompress(data, max_length)
            largest.append(len(out))
            return out

        def __getattr__(self, name):  # eof, unused_data, unconsumed_tail, flush
            return getattr(self._inner, name)

    monkeypatch.setattr(busy.zlib, "decompressobj", Watched)
    with pytest.raises(busy.SourceError, match="too large"):
        busy.fetch("https://calendar.example.com/bomb.ics")
    assert max(largest) <= busy.MAX_BYTES + 1


def test_an_answer_packed_in_a_way_we_cannot_limit_is_refused(web):
    web.pages["https://calendar.example.com/a.ics"] = FakeResponse(body=b"...", encoding="br")
    with pytest.raises(busy.SourceError, match="cannot read"):
        busy.fetch("https://calendar.example.com/a.ics")


def test_fr33_no_proposal_after_the_known_busy_times():
    """The busy times reach until now + 28 days; on day 28 a proposal after that time of day
    ignored the calendar (fourth round)."""
    every_day = [Window(weekday=d, earliest=time(8), latest=time(18)) for d in range(7)]
    starts = proposals(every_day, 60, NOW, [], until=END)
    assert starts and max(starts) + timedelta(hours=1) <= END


def test_feed_tokens_are_hidden_in_the_access_log(caplog):
    """Through uvicorn's own logger, as uvicorn logs a request (fifth round), also with a double
    slash and a query."""
    import app.main  # noqa: F401  (adds the filter)

    paths = [
        "/api/feed/Secret-Token_123.ics",
        "/api/feed//Secret-Token_123.ics",
        "/api/feed/Secret-Token_123.ics?x=1",
    ]
    access = logging.getLogger("uvicorn.access")
    with caplog.at_level(logging.INFO, logger="uvicorn.access"):
        for path in paths:
            access.info('%s - "%s %s HTTP/%s" %d', "1.2.3.4:5", "GET", path, "1.1", 200)
    assert "Secret" not in caplog.text
    assert caplog.text.count("/api/feed/***") == 3


# --- Sixth round: the fetch -------------------------------------------------------------------


def test_nothing_may_follow_the_end_of_the_packed_data(web):
    """zlib keeps whatever follows the end of a gzip stream, without limit and without output to
    count: 32 bytes of calendar and then 50 MB took 2 GB and 10 s (sixth round)."""
    packed = gzip.compress(b"BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n")
    cases = {
        "garbage.ics": packed + b"x" * (6 * 1024 * 1024),  # in later chunks
        "tail.ics": packed + b"x" * 10,  # in the same chunk
        "two.ics": packed + packed,  # a second gzip member: refused, not cut off silently
    }
    for name, body in cases.items():
        url = f"https://calendar.example.com/{name}"
        web.pages[url] = FakeResponse(body=body, encoding="gzip", chunk=64 * 1024)
        with pytest.raises(busy.SourceError, match="cannot read"):
            busy.fetch(url)


def test_broken_or_cut_off_packing_is_a_message(web):
    raw_deflate = zlib.compressobj(wbits=-15)
    cases = {
        "raw.ics": (raw_deflate.compress(b"BEGIN:VCALENDAR") + raw_deflate.flush(), "deflate"),
        "cut.ics": (gzip.compress(b"BEGIN:VCALENDAR" * 100)[:-10], "gzip"),
    }
    for name, (body, encoding) in cases.items():
        url = f"https://calendar.example.com/{name}"
        web.pages[url] = FakeResponse(body=body, encoding=encoding)
        with pytest.raises(busy.SourceError, match="cannot read"):
            busy.fetch(url)


def test_the_bytes_sent_count_as_well(web):
    """Also packed, more than 5 MB on the wire are refused (sixth round)."""
    body = gzip.compress(os.urandom(6 * 1024 * 1024))  # does not shrink
    web.pages["https://calendar.example.com/big.ics"] = FakeResponse(body=body, encoding="gzip")
    with pytest.raises(busy.SourceError, match="too large"):
        busy.fetch("https://calendar.example.com/big.ics")


@pytest.fixture
def trickle(monkeypatch):
    """A real server on this machine that sends the start of its headers and then one byte at a
    time, never finishing them (sixth round: fetch() still ran after 45 s)."""
    server = socket.create_server(("127.0.0.1", 0))
    port = server.getsockname()[1]
    stop = threading.Event()

    def serve():
        conn, _ = server.accept()
        with conn:
            conn.recv(4096)
            conn.sendall(b"HTTP/1.1 200 OK\r\nX-a: ")
            while not stop.wait(0.1):
                try:
                    conn.sendall(b"a")
                except OSError:
                    return

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    monkeypatch.setattr(
        busy, "pinned", lambda url, address: (f"http://127.0.0.1:{port}/a.ics", {"Host": "x"}, {})
    )
    yield
    stop.set()
    server.close()


def test_headers_that_trickle_in_end_at_the_deadline(trickle):
    """Ended by the time check or by the watchdog, whichever comes first; fetch() calls both
    "too slow"."""
    started = busy.clock.monotonic()
    core = busy.httpcore
    ended = (core.TimeoutException, core.NetworkError, core.ProtocolError)
    with (
        pytest.raises(ended),
        busy._open(
            "https://calendar.example.com/a.ics", ipaddress.ip_address("127.0.0.1"), started + 1
        ),
    ):
        pass
    assert busy.clock.monotonic() - started < 2


def test_the_watchdog_shuts_a_blocked_read_at_the_deadline():
    """Below the reads of httpcore (e.g. in the TLS handshake, which reads several times with
    one timeout) the socket is shut down at the deadline."""
    ours, theirs = socket.socketpair()
    with theirs:
        stream = busy._DeadlineStream(_Plain(ours), busy.clock.monotonic() + 0.5)
        started = busy.clock.monotonic()
        assert stream._stream.read(1024, None) == b""  # blocked without a timeout, then shut
        assert busy.clock.monotonic() - started < 2
        stream.close()


class _Plain(busy.httpcore.NetworkStream):
    def __init__(self, sock):
        self._sock = sock

    def read(self, max_bytes, timeout=None):
        self._sock.settimeout(timeout)
        return self._sock.recv(max_bytes)

    def close(self):
        self._sock.close()

    def get_extra_info(self, info):
        return self._sock if info == "socket" else None


def test_at_most_three_fetches_for_the_pages_and_one_for_the_tick(web):
    """Each holds up to 5 MB in the web server (sixth round); tries from the pages never take
    the tick's (seventh round: four connects at the tick stopped every calendar)."""
    pages = busy.FETCHES["page"]
    for _ in range(3):
        assert pages.acquire(timeout=1)
    try:
        with pytest.raises(busy.FetchBusy):
            busy.fetch("https://calendar.example.com/a.ics")
        web.pages["https://calendar.example.com/a.ics"] = FakeResponse(body=b"BEGIN:VCALENDAR")
        assert busy.fetch("https://calendar.example.com/a.ics", "tick") == b"BEGIN:VCALENDAR"
    finally:
        for _ in range(3):
            pages.release()


# --- Sixth round: the parser ------------------------------------------------------------------


def test_a_calendar_that_starts_with_a_bom_is_read():
    """Some exports from Windows (.NET, timetables) start with a byte order mark."""
    event = "DTSTART:20261202T130000Z\r\nDTEND:20261202T140000Z\r\n"
    assert parse_busy(b"\xef\xbb\xbf" + ics(event), NOW, END) == [
        (utc(2026, 12, 2, 13), utc(2026, 12, 2, 14))
    ]


def test_reminders_and_other_components_are_skipped_whole():
    """A reminder (VALARM) in every event counted twice towards MAX_COMPONENTS and was parsed;
    to-dos are not busy times at all (sixth round)."""
    alarm = (
        "BEGIN:VALARM\r\nTRIGGER:-PT15M\r\nACTION:DISPLAY\r\nDTSTART:20261202T000000Z\r\n"
        "END:VALARM\r\n"
    )
    event = f"DTSTART:20261202T130000Z\r\nDTEND:20261202T140000Z\r\n{alarm}"
    todo = "BEGIN:VTODO\r\nDTSTART:20261203T130000Z\r\nEND:VTODO\r\n"
    raw = ics(event).replace(b"END:VCALENDAR", todo.encode() + b"END:VCALENDAR")
    prepared = ics_parse.prepare(raw)
    assert b"VALARM" not in prepared and b"VTODO" not in prepared
    assert parse_busy(raw, NOW, END) == [(utc(2026, 12, 2, 13), utc(2026, 12, 2, 14))]
    many = ics(*[event] * (ics_parse.MAX_COMPONENTS // 2 + 10))  # over the limit with alarms
    ics_parse.check_size(many)  # only the events count
    assert ics_parse.prepare(many).count(b"BEGIN:VEVENT") == ics_parse.MAX_COMPONENTS // 2 + 10


def test_a_zone_with_the_same_days_but_another_hour_is_not_taken_for_a_known_one():
    """Chisinau changes on the same Sundays as Athens, but an hour earlier: read by its own
    rules, not as Europe/Athens (sixth round)."""
    chisinau = (
        "BEGIN:VTIMEZONE\r\nTZID:Customized Time Zone\r\n"
        "BEGIN:STANDARD\r\nDTSTART:16010101T030000\r\nTZOFFSETFROM:+0300\r\nTZOFFSETTO:+0200\r\n"
        "RRULE:FREQ=YEARLY;BYDAY=-1SU;BYMONTH=10\r\nEND:STANDARD\r\n"
        "BEGIN:DAYLIGHT\r\nDTSTART:16010101T020000\r\nTZOFFSETFROM:+0200\r\nTZOFFSETTO:+0300\r\n"
        "RRULE:FREQ=YEARLY;BYDAY=-1SU;BYMONTH=3\r\nEND:DAYLIGHT\r\nEND:VTIMEZONE\r\n"
    )
    assert b"VTIMEZONE" in ics_parse.prepare(ics_in_zone(chisinau))  # kept, not replaced
    athens = chisinau.replace("T030000", "T040000").replace("T020000", "T030000")
    assert b"VTIMEZONE" not in ics_parse.prepare(ics_in_zone(athens))


PLACEHOLDER = "placeholder-not-a-key"


def test_the_fork_server_starts_without_the_secrets(monkeypatch):
    seen: list[dict] = []
    monkeypatch.setattr(
        ics_parse.multiprocessing.forkserver,
        "ensure_running",
        lambda: seen.append(dict(os.environ)),
    )
    monkeypatch.setenv("SECRET_KEY", PLACEHOLDER)
    monkeypatch.setenv("PATH", "/usr/bin")
    ics_parse.start_fork_server()
    [environment] = seen
    assert "SECRET_KEY" not in environment and "DATABASE_URL" not in environment
    assert environment["PATH"] == "/usr/bin"
    assert os.environ["SECRET_KEY"] == PLACEHOLDER  # the web server keeps its own
    assert environment[ics_parse.IN_FORK_SERVER] == "1"
    assert ics_parse.IN_FORK_SERVER not in os.environ
    monkeypatch.setenv(ics_parse.IN_FORK_SERVER, "1")  # inside the fork server: nothing starts
    ics_parse.start_fork_server()
    assert len(seen) == 1


# --- Seventh round ------------------------------------------------------------------------------


def test_a_body_cut_by_the_watchdog_is_not_taken_for_its_end():
    """Without a length the end of the connection ends the body; a calendar cut there could be
    stored. After the deadline an empty read is a timeout."""

    class Blocking(_Plain):  # waits without a timeout, so only the watchdog ends the read
        def read(self, max_bytes, timeout=None):
            return super().read(max_bytes, None)

    ours, theirs = socket.socketpair()
    with theirs:
        stream = busy._DeadlineStream(Blocking(ours), busy.clock.monotonic() + 0.3)
        with pytest.raises(busy.httpcore.ReadTimeout):
            stream.read(1024, 5)
        stream.close()


def test_a_failed_tls_handshake_leaves_no_watchdog():
    class Failing(_Plain):
        def start_tls(self, *args, **kwargs):
            raise busy.httpcore.ConnectError("wrong host name")

    ours, theirs = socket.socketpair()
    with theirs:
        stream = busy._DeadlineStream(Failing(ours), busy.clock.monotonic() + 30)
        with pytest.raises(busy.httpcore.ConnectError):
            stream.start_tls(None, "calendar.example.com", 5)
        stream._watchdog.join(1)
        assert not stream._watchdog.is_alive()
        ours.close()


@pytest.mark.parametrize(
    "address",
    [
        "64:ff9b::a9fe:a9fe",
        "::7f00:1",
        "168.63.129.16",
        "::ffff:7f00:1",
        "2002:7f00:1::1",
        "::ffff:0:7f00:1",  # SIIT (eighth round)
    ],
)
def test_addresses_that_lead_into_the_own_network_in_disguise_are_refused(address):
    """NAT64 of the metadata service, IPv4-compatible loopback, Azure's WireServer, mapped and
    6to4 forms of internal addresses (seventh round)."""
    assert not busy._public(ipaddress.ip_address(address))


def test_public_addresses_stay_public():
    for address in ("93.184.216.34", "2606:2800:220:1:248:1893:25c8:1946", "64:ff9b::5db8:d822"):
        assert busy._public(ipaddress.ip_address(address))


def test_a_dead_fork_server_is_started_again_without_the_secrets(monkeypatch):
    started: list[int] = []
    monkeypatch.setattr(ics_parse, "start_fork_server", lambda: started.append(1))
    monkeypatch.setattr(ics_parse, "_fork_server_down", lambda: False)
    ics_parse.ensure_fork_server()
    assert started == []
    monkeypatch.setattr(ics_parse, "_fork_server_down", lambda: True)
    ics_parse.ensure_fork_server()
    assert started == [1]


def test_the_tick_gives_a_fetch_10_seconds(web, monkeypatch):
    """Eighth round: every second of a slow feed is taken from the other calendars of the tick.
    #32: connecting from the page has the same 10 s, so what connects also reads in the tick."""
    deadlines: list[float] = []
    monkeypatch.setattr(busy.clock, "monotonic", lambda: 100.0)

    @contextmanager
    def open_(url, address, deadline):
        deadlines.append(deadline)
        yield FakeResponse(body=b"BEGIN:VCALENDAR")

    monkeypatch.setattr(busy, "_open", open_)
    busy.fetch("https://calendar.example.com/a.ics", "tick")
    busy.fetch("https://calendar.example.com/a.ics")
    assert deadlines == [110.0, 110.0]

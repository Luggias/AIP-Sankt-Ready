"""The connected calendar without database (CS 1): reading busy times from an .ics (FR-32),
proposed slots (FR-33) and the fence around fetching a link the student typed.
"""

import ipaddress
import logging
import socket
from contextlib import contextmanager
from datetime import UTC, datetime, time, timedelta

import pytest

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
    def __init__(self, status=200, body=b"", location=None):
        self.status_code = status
        self.headers = {"location": location} if location else {}
        self.is_redirect = location is not None
        self._body = body

    def iter_bytes(self):
        for i in range(0, len(self._body), 1024 * 1024):
            yield self._body[i : i + 1024 * 1024]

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
    def open_(url, address, timeout):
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
        raise busy.httpx.InvalidURL(f"bad {secret}")  # not an httpx.HTTPError

    monkeypatch.setattr(busy, "_open", broken)
    with caplog.at_level(logging.WARNING), pytest.raises(busy.SourceError, match="cannot be read"):
        busy.fetch(secret)
    # The link gives read access to the calendar: never in the logs (review of PR #14 by CS 2).
    assert "s3cr3t-token" not in caplog.text
    assert "InvalidURL" in caplog.text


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
    the tick busy. 20 seconds for all hops together."""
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
    rule refuses it before anything is expanded."""
    started = busy.clock.monotonic()
    with pytest.raises(busy.SourceError, match="repeat too often"):
        parse_busy(
            ics("DTSTART:00010101T080000\r\nDTEND:00010101T090000\r\nRRULE:FREQ=HOURLY\r\n"),
            NOW,
            END,
        )
    assert busy.clock.monotonic() - started < 1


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
    with pytest.raises(busy.SourceError, match="repeat too often"):
        parse_busy(ics(*[event] * 400), NOW, END)  # 400 x 336 extra dates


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
    started = busy.clock.monotonic()
    with pytest.raises(busy.SourceError, match="repeat too often"):
        parse_busy(
            ics_in_zone(
                evil, "DTSTART;TZID=Evil:20261202T140000\r\nDTEND;TZID=Evil:20261202T150000\r\n"
            ),
            NOW,
            END,
        )
    assert busy.clock.monotonic() - started < 1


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
    """The 20 seconds also hold for connecting and the headers: each hop gets at most half of
    what is left, and a redirect after the time is up is not followed."""
    timeouts: list[float] = []
    now = iter([0, 0, 15, 25])  # the deadline is set at 0; hops start at 0, 15 and 25 s
    monkeypatch.setattr(busy.clock, "monotonic", lambda: next(now))

    @contextmanager
    def open_(url, address, timeout):
        timeouts.append(timeout)
        yield FakeResponse(302, location="https://calendar.example.com/next.ics")

    monkeypatch.setattr(busy, "_open", open_)
    with pytest.raises(busy.SourceError, match="too slow"):
        busy.fetch("https://calendar.example.com/a.ics")
    assert timeouts == [10, 2.5]  # min(10, 20 / 2), then (20 - 15) / 2


# --- Review of PR #14 by CS 2, fourth round -------------------------------------------------


def test_a_rule_that_never_matches_is_stopped_by_the_hard_limit(monkeypatch):
    """30 February: the estimate counts periods, so it passed, and the library searched day by day
    until the year 9999 without ever returning, so the 5 seconds never got a turn. The process of
    its own is ended after HARD_SECONDS (here 1 second instead of 8)."""
    monkeypatch.setattr(ics_parse, "HARD_SECONDS", 1)
    never = (
        "DTSTART:20261201T080000Z\r\nDTEND:20261201T090000Z\r\n"
        "RRULE:FREQ=DAILY;BYMONTH=2;BYMONTHDAY=30\r\n"
    )
    started = busy.clock.monotonic()
    with pytest.raises(busy.SourceError, match="too long"):
        parse_busy(ics(*[never] * 5), NOW, END)
    assert busy.clock.monotonic() - started < 3


def outlook_series(count: int, since: int) -> bytes:
    """Weekly series at 08:00 in Outlook's own time zone (Windows name, rules from 1601)."""
    name = "W. Europe Standard Time"
    zone_text = (
        f"BEGIN:VTIMEZONE\r\nTZID:{name}\r\n"
        "BEGIN:STANDARD\r\nDTSTART:16010101T030000\r\nTZOFFSETFROM:+0200\r\nTZOFFSETTO:+0100\r\n"
        "RRULE:FREQ=YEARLY;INTERVAL=1;BYDAY=-1SU;BYMONTH=10\r\nEND:STANDARD\r\n"
        "BEGIN:DAYLIGHT\r\nDTSTART:16010101T020000\r\nTZOFFSETFROM:+0100\r\nTZOFFSETTO:+0200\r\n"
        "RRULE:FREQ=YEARLY;INTERVAL=1;BYDAY=-1SU;BYMONTH=3\r\nEND:DAYLIGHT\r\nEND:VTIMEZONE\r\n"
    )
    events = [
        f"DTSTART;TZID={name}:{since}0105T080000\r\nDTEND;TZID={name}:{since}0105T083000\r\n"
        f"RRULE:FREQ=WEEKLY;BYDAY={['MO', 'TU', 'WE', 'TH', 'FR'][i % 5]}\r\n"
        for i in range(count)
    ]
    return ics_in_zone(zone_text, *events)


def test_outlook_series_are_read_quickly_with_the_right_times():
    """Outlook's own time zone made every series expensive: 40 weekly series since 2010 were
    refused after 5 seconds. The Windows name is read as Europe/Berlin instead."""
    started = busy.clock.monotonic()
    found = parse_busy(outlook_series(40, 2010), NOW, END)
    assert busy.clock.monotonic() - started < 2
    # 08:00 in Zurich is 07:00 UTC in winter; Tuesday 1 December at 08:00 is already past (NOW)
    assert found[0] == (utc(2026, 12, 2, 7), utc(2026, 12, 2, 7, 30))
    assert len(found) == 40 * 4  # each weekday 8 times in four weeks, 40 series over 5 days


def test_fr33_no_proposal_after_the_known_busy_times():
    """The busy times reach until now + 28 days; on day 28 a proposal after that time of day
    ignored the calendar (fourth round)."""
    every_day = [Window(weekday=d, earliest=time(8), latest=time(18)) for d in range(7)]
    starts = proposals(every_day, 60, NOW, [], until=END)
    assert starts and max(starts) + timedelta(hours=1) <= END


def test_feed_tokens_are_hidden_in_the_access_log():
    from app.main import HideFeedTokens

    record = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        "",
        0,
        '%s - "%s %s HTTP/%s" %d',
        ("1.2.3.4:5", "GET", "/api/feed/Secret-Token_123.ics", "1.1", 200),
        None,
    )
    assert HideFeedTokens().filter(record)
    assert "Secret" not in record.getMessage()
    assert "/api/feed/***" in record.getMessage()

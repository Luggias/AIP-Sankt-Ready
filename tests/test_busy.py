"""The connected calendar without database (CS 1): reading busy times from an .ics (FR-32),
proposed slots (FR-33) and the fence around fetching a link the student typed.
"""

import socket
from datetime import UTC, datetime, time, timedelta

import pytest

from app.services import busy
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
    """Fake DNS (``hosts``) and fake answers (``pages``) for busy.fetch."""

    class Web:
        hosts = {"calendar.example.com": "93.184.216.34", "evil.example.com": "10.0.0.5"}
        pages: dict[str, FakeResponse] = {}
        asked: list[str] = []

    def getaddrinfo(host, *args, **kwargs):
        if host not in Web.hosts:
            raise socket.gaierror("unknown")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (Web.hosts[host], 443))]

    def stream(method, url, **kwargs):
        assert kwargs["follow_redirects"] is False  # every hop is checked here
        Web.asked.append(url)
        return Web.pages[url]

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    monkeypatch.setattr(busy.httpx, "stream", stream)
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


def test_any_unexpected_error_while_fetching_becomes_a_message(web, monkeypatch):
    def broken(*args, **kwargs):
        raise busy.httpx.InvalidURL("bad")  # not an httpx.HTTPError

    monkeypatch.setattr(busy.httpx, "stream", broken)
    with pytest.raises(busy.SourceError, match="cannot be read"):
        busy.fetch("https://calendar.example.com/a.ics")

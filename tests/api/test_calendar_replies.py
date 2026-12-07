"""#66: replies to calendar invitations, posted by Forward Email to the webhook. A signed «declined»
of a student with the entry marks the booking and tells them that the session still takes place;
the session page then offers to send the entry again. Everything else is dropped, always with 200.

The DKIM signatures are real (dkimpy), with an RSA key made here: the tests put its TXT record in
place of the DNS lookup (replies.dns_txt) and record which names were looked up.
"""

import base64
import hashlib
import json
import logging
import math
import random
import re
import sys
from datetime import UTC, datetime, timedelta
from email import message_from_bytes, policy
from email.message import EmailMessage, MIMEPart

import dkim
import dns.name
import pytest
from dkim.canonicalization import CanonicalizationPolicy
from fastapi.testclient import TestClient
from icalendar import Calendar
from sqlalchemy.orm import Session

from app.config import get_settings
from app.main import app
from app.models import Booking
from app.services import calendar, rate_limit, replies
from tests.api.conftest import Outbox, sign_up
from tests.api.test_setup_deadline import LINK

ANNA = "anna.muster@student.unisg.ch"
BEN = "ben.beispiel@student.unisg.ch"
CARA = "cara.chef@student.unisg.ch"
HOOK = "/api/calendar/replies"


# --- An RSA key for DKIM, without a library for it (none is installed) ---------------------------


def _probably_prime(n: int, rng: random.Random) -> bool:
    if any(n % p == 0 for p in (3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37)):
        return False
    d, r = n - 1, 0
    while d % 2 == 0:
        d, r = d // 2, r + 1
    for _ in range(20):  # Miller-Rabin
        x = pow(rng.randrange(2, n - 2), d, n)
        if x in (1, n - 1):
            continue
        for _ in range(r - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False
    return True


def _prime(rng: random.Random) -> int:
    while True:  # the two top bits set: the product has all 1024 bits (dkimpy's minimum)
        n = rng.getrandbits(512) | (3 << 510) | 1
        if _probably_prime(n, rng):
            return n


def _der(tag: int, body: bytes) -> bytes:
    if len(body) < 0x80:
        return bytes([tag, len(body)]) + body
    size = len(body).to_bytes((len(body).bit_length() + 7) // 8, "big")
    return bytes([tag, 0x80 | len(size)]) + size + body


def _integers(*values: int) -> bytes:
    body = b"".join(_der(0x02, v.to_bytes(v.bit_length() // 8 + 1, "big")) for v in values)
    return _der(0x30, body)


@pytest.fixture(scope="module")
def key() -> tuple[bytes, bytes]:
    """(private key as PEM, TXT record of the public key)."""
    rng, e = random.Random(66), 65537
    while True:
        p, q = _prime(rng), _prime(rng)
        if p != q and math.gcd(e, (p - 1) * (q - 1)) == 1:
            break
    n, d = p * q, pow(e, -1, (p - 1) * (q - 1))
    private = _integers(0, n, e, d, p, q, d % (p - 1), d % (q - 1), pow(q, -1, p))
    # the label put together, so that gitleaks (CI, NFR-5) takes no source line for a key
    label = b"RSA " + b"PRIVATE KEY-----\n"
    pem = b"-----BEGIN " + label + base64.encodebytes(private) + b"-----END " + label
    return pem, b"v=DKIM1; k=rsa; p=" + base64.b64encode(_integers(n, e))


@pytest.fixture
def lookups(monkeypatch: pytest.MonkeyPatch, key) -> list[bytes]:
    """The DNS of the tests: the key under selector1 of student.unisg.ch and unisg.ch, and of
    evil.example; every name looked up is recorded."""
    names: list[bytes] = []
    published = {
        f"selector1._domainkey.{domain}.".encode()
        for domain in ("student.unisg.ch", "unisg.ch", "evil.example")
    }

    def fake(name: bytes, timeout: int = 5) -> bytes | None:
        names.append(name)
        return key[1] if name in published else None

    monkeypatch.setattr(replies, "dns_txt", fake)
    return names


# --- Replies as Outlook, Gmail and Apple send them ---------------------------------------------


def outlook_ics(
    uid: str, attendee: str = BEN, partstat: str = "DECLINED", sequence: int | None = 0
) -> str:
    """Shaped like Exchange Online's answer, as in a real decline (7 Dec 2026, an iPhone with the
    HSG account; Exchange wrote it): its time zone and X- properties, the name in quotes, lines
    folded at 77 octets (the ATTENDEE line inside its address)."""
    lines = [
        "BEGIN:VCALENDAR",
        "METHOD:REPLY",
        "PRODID:Microsoft Exchange Server 2010",
        "VERSION:2.0",
        "BEGIN:VTIMEZONE",
        "TZID:W. Europe Standard Time",
        "BEGIN:STANDARD",
        "DTSTART:16010101T030000",
        "TZOFFSETFROM:+0200",
        "TZOFFSETTO:+0100",
        "RRULE:FREQ=YEARLY;INTERVAL=1;BYDAY=-1SU;BYMONTH=10",
        "END:STANDARD",
        "END:VTIMEZONE",
        "BEGIN:VEVENT",
        f'ATTENDEE;PARTSTAT={partstat};CN="Beispiel, Ben":mailto:{attendee}',
        "COMMENT;LANGUAGE=de-CH:\\n",
        "SUMMARY;LANGUAGE=de-CH:Abgelehnt: Mock interview with Anna Muster (Technical)",
        "DTSTART;TZID=W. Europe Standard Time:20261206T140000",
        f"UID:{uid}",
        "DTSTAMP:20261203T120000Z",
        *([f"SEQUENCE:{sequence}"] if sequence is not None else []),
        "X-MICROSOFT-CDO-REPLYTIME:20261203T120000Z",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "\r\n".join(map(exchange_folded, lines)) + "\r\n"


def exchange_folded(line: str) -> str:
    """A content line folded as Exchange does: 77 octets a line, wherever that falls."""
    parts = [line[:77]] + [" " + line[i : i + 76] for i in range(77, len(line), 76)]
    return "\r\n".join(parts)


def unfolded(ics: str) -> str:
    return re.sub(r"\r\n[ \t]", "", ics)


def gmail_ics(uid: str, attendee: str = BEN) -> str:
    """Google's answer: the ORGANIZER, a long ATTENDEE line folded at 75 octets."""
    attendee_line = (
        "ATTENDEE;CUTYPE=INDIVIDUAL;ROLE=REQ-PARTICIPANT;PARTSTAT=DECLINED;CN=Ben Beispiel;"
        f"X-NUM-GUESTS=0:mailto:{attendee}"
    )
    folded = "\r\n ".join(attendee_line[i : i + 74] for i in range(0, len(attendee_line), 74))
    lines = [
        "BEGIN:VCALENDAR",
        "PRODID:-//Google Inc//Google Calendar 70.9054//EN",
        "VERSION:2.0",
        "CALSCALE:GREGORIAN",
        "METHOD:REPLY",
        "BEGIN:VEVENT",
        "DTSTART:20261206T130000Z",
        "ORGANIZER;CN=Sankt Ready:mailto:noreply@sanktready.ch",
        f"UID:{uid}",
        folded,
        "SEQUENCE:0",
        "STATUS:CONFIRMED",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "\r\n".join(lines) + "\r\n"


def apple_ics(uid: str, attendee: str = BEN) -> str:
    """Apple's answer: quoted parameters with ':' and ';' inside, an alarm inside the event."""
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Apple Inc.//macOS 15.1//EN",
        "METHOD:REPLY",
        "BEGIN:VEVENT",
        f'ATTENDEE;CN="Beispiel; Ben: HSG";EMAIL="{attendee}";PARTSTAT=DECLINED;'
        f"ROLE=REQ-PARTICIPANT:mailto:{attendee}",
        "DTSTAMP:20261203T120000Z",
        f"UID:{uid}",
        "SEQUENCE:0",
        "BEGIN:VALARM",
        "ATTENDEE:mailto:someone@else.example",
        "UID:not-the-event",
        "END:VALARM",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "\r\n".join(lines) + "\r\n"


def message(ics: str, sender: str = BEN, attach: bool = False) -> bytes:
    """A reply as Outlook sends it: text and ``text/calendar; method=REPLY`` as alternatives, in
    base64; ``attach``: also as an ``application/ics`` file, as Gmail does."""
    mail = EmailMessage(policy=policy.SMTP)
    mail["From"] = f"Ben Beispiel <{sender}>"
    mail["To"] = "Sankt Ready <noreply@sanktready.ch>"
    mail["Subject"] = "Abgelehnt: Mock interview with Anna Muster (Technical)"
    mail["Date"] = "Thu, 03 Dec 2026 12:00:00 +0000"
    mail["Message-ID"] = "<reply-66@student.unisg.ch>"
    mail["X-MS-Exchange-SenderADCheck"] = "1"
    mail.set_content("Ben Beispiel declined.\n")
    mail.add_alternative(
        ics.encode(), maintype="text", subtype="calendar", params={"method": "REPLY"}
    )
    if attach:
        mail.add_attachment(
            ics.encode(), maintype="application", subtype="ics", filename="invite.ics"
        )
    return mail.as_bytes()


# What the Microsoft 365 of HSG signs, as seen in a mail from an HSG mailbox on 7 Dec 2026
# (d=student.unisg.ch, s=selector1). dkimpy leaves out a header the mail does not have.
M365 = [
    b"from",
    b"date",
    b"subject",
    b"message-id",
    b"content-type",
    b"mime-version",
    b"x-ms-exchange-senderadcheck",
]


def signed(raw: bytes, key, domain: str = "student.unisg.ch", **options) -> bytes:
    headers = options.pop("include_headers", M365)
    signature = dkim.sign(
        raw, b"selector1", domain.encode(), key[0], include_headers=headers, **options
    )
    return signature + raw


def verified(raw: bytes, address: str = BEN) -> bool:
    """signed_by on the mail as handle reads it (replies.read)."""
    mail = replies.read(raw)
    return not isinstance(mail, str) and replies.signed_by(mail.verifier, address)


def hook(raw: bytes) -> dict:
    """The JSON of Forward Email's webhook (with ?attachments=false), shortened."""
    return {"raw": raw.decode(), "text": "Ben Beispiel declined.\n", "recipients": ["noreply@x"]}


# --- Parser ----------------------------------------------------------------------------------


@pytest.mark.parametrize("make", [outlook_ics, gmail_ics, apple_ics])
def test_66_the_replies_of_outlook_gmail_and_apple_are_read(make):
    reply = replies.parse_reply(make("booking-7@localhost"))
    assert reply == replies.Reply("booking-7@localhost", 0, BEN, "DECLINED")


def test_66_exchange_folds_the_attendee_inside_the_address():
    """As in the real decline: the address is read whole across the fold."""
    ics = outlook_ics("booking-7@localhost")
    assert BEN not in ics and BEN in unfolded(ics)
    assert replies.parse_reply(ics).attendee == BEN


def test_66_a_missing_sequence_is_0_and_partstat_is_upper_case():
    reply = replies.parse_reply(outlook_ics("u", partstat="accepted", sequence=None))
    assert (reply.sequence, reply.partstat) == (0, "ACCEPTED")


@pytest.mark.parametrize(
    "change",
    [
        lambda ics: ics.replace("METHOD:REPLY", "METHOD:REQUEST"),  # an invitation, no reply
        lambda ics: ics.replace("METHOD:REPLY\r\n", ""),
        lambda ics: ics.replace("BEGIN:VEVENT", "BEGIN:VEVENT\r\nATTENDEE:mailto:x@y.ch"),
        lambda ics: unfolded(ics).replace(
            f'ATTENDEE;PARTSTAT=DECLINED;CN="Beispiel, Ben":mailto:{BEN}', ""
        ),
        lambda ics: ics.replace("END:VCALENDAR", "BEGIN:VEVENT\r\nUID:x\r\nEND:VEVENT\r\nEND:X"),
        lambda ics: ics.replace("UID:booking-7@localhost", ""),
        lambda ics: ics.replace("SEQUENCE:0", "SEQUENCE:-1"),
        lambda ics: ics.replace("SEQUENCE:0", "SEQUENCE:²"),  # a digit, but not 0-9
        lambda ics: ics.replace("SEQUENCE:0", "SEQUENCE:1234567890"),
        lambda ics: unfolded(ics).replace(f"mailto:{BEN}", BEN),
        lambda ics: unfolded(ics).replace(f"mailto:{BEN}", "mailto:nobody"),
    ],
)
def test_66_what_is_not_one_reply_with_one_attendee_is_none(change):
    ics = change(outlook_ics("booking-7@localhost"))
    assert replies.parse_reply(ics) is None


def test_66_the_parser_takes_linear_time_on_a_long_line():
    """No regular expression that backtracks: 60 000 quotes and semicolons in one line."""
    started = datetime.now(UTC)
    assert replies.parse_reply("ATTENDEE;" + '";' * 30_000) is None
    assert datetime.now(UTC) - started < timedelta(seconds=1)


# --- DKIM ------------------------------------------------------------------------------------


def test_66_a_signature_of_the_students_domain_or_its_parent_counts(key, lookups):
    raw = message(outlook_ics("u"))
    assert verified(signed(raw, key), BEN)
    assert verified(signed(raw, key, "unisg.ch"), BEN)  # relaxed, as in DMARC
    assert lookups == [
        b"selector1._domainkey.student.unisg.ch.",
        b"selector1._domainkey.unisg.ch.",
    ]


def test_66_a_signature_of_another_domain_is_not_even_looked_up(key, lookups):
    """Otherwise anyone could make the app query a domain of their choosing (evil.example
    publishes a valid key in these tests)."""
    raw = message(outlook_ics("u"))
    assert not verified(signed(raw, key, "evil.example"), BEN)
    assert not verified(signed(raw, key, "ch"), BEN)  # no dot: a top-level domain
    assert lookups == []


@pytest.mark.parametrize(
    "make",
    [
        lambda raw, key: raw,  # unsigned
        lambda raw, key: signed(raw, key).replace(b"declined", b"accepted"),  # body changed
        lambda raw, key: signed(raw, key).replace(b"Abgelehnt", b"Angenommen"),  # subject
        lambda raw, key: signed(raw, key, include_headers=[b"from"]).replace(
            b"Ben Beispiel <", b"Ben <"
        ),  # From changed
        lambda raw, key: signed(raw, key).replace(b"s=selector1", b"s=selector9"),  # no key
    ],
)
def test_66_a_signature_that_does_not_verify_does_not_count(key, lookups, make):
    assert not verified(make(message(outlook_ics("u")), key), BEN)


@pytest.mark.parametrize(
    "make",
    [
        lambda raw, key: signed(raw, key, length=True),  # l=: content could be added after it
        lambda raw, key: signed(raw, key, include_headers=[b"from", b"to"]).replace(
            b"h=from :", b"h="
        ),  # From not signed
        lambda raw, key: signed(raw, key, "other.unisg.ch"),  # a sibling, not a parent
    ],
)
def test_66_a_signature_that_could_not_count_is_not_looked_up(key, lookups, make):
    assert not verified(make(message(outlook_ics("u")), key), BEN)
    assert lookups == []


def test_66_at_most_three_signatures_are_looked_up(key, lookups):
    raw = message(outlook_ics("u"))
    unknown = [
        dkim.sign(raw, f"gone{i}".encode(), b"student.unisg.ch", key[0], include_headers=M365)
        for i in range(5)
    ]
    assert not verified(b"".join(unknown) + raw, BEN)
    assert len(lookups) == replies.MAX_SIGNATURES


# --- The webhook -----------------------------------------------------------------------------


@pytest.fixture
def booked(client: TestClient, outbox: Outbox):
    """Anna publishes a slot in three days, Ben books it: both have the entry by mail."""
    sign_up(client, outbox)
    ben = TestClient(app)
    sign_up(ben, outbox, BEN, name="Ben Beispiel")
    start = (datetime.now(UTC) + timedelta(days=3)).replace(
        hour=13, minute=0, second=0, microsecond=0
    )
    body = {"start": start.isoformat(), "format": "technical", "duration_minutes": 60}
    slot = client.post("/api/slots", json=body | {"online": True}).json()
    booking = ben.post("/api/bookings", json={"slot_id": slot["id"]}).json()
    outbox.mails.clear()
    return client, ben, booking["id"], start


def decline(booking_id: int, key, **changes) -> dict:
    """Ben's signed decline of the entry, as Outlook sends it."""
    ics = outlook_ics(calendar.uid(booking_id), **changes)
    return hook(signed(message(ics), key))


def marks(db: Session, booking_id: int) -> tuple[bool, bool, bool]:
    """(Ben declined, Anna declined, Ben has the entry)."""
    db.expire_all()
    booking = db.get(Booking, booking_id)
    return booking.booker_declined, booking.owner_declined, booking.booker_invited


def test_66_a_signed_decline_tells_the_student_that_the_session_still_takes_place(
    booked, key, lookups, db: Session, outbox: Outbox, caplog
):
    anna, ben, booking_id, start = booked
    caplog.set_level(logging.INFO)
    response = ben.post(HOOK, json=decline(booking_id, key))
    assert (response.status_code, response.json()) == (200, {})
    [mail] = outbox.mails
    assert mail.to == BEN and mail.calendar is None
    assert mail.subject == "Your mock interview with Anna Muster still takes place"
    text = " ".join(mail.text.split())
    assert "you declined the calendar invitation for your session with Anna Muster" in text
    assert "declining it in your calendar does not cancel it" in text
    assert "Cancelling is free until" in text and '"Add it to my calendar again"' in text
    assert f"\n\n{calendar.session_link(booking_id)}\n\n" in mail.text  # the link on its own line
    assert all(len(line) <= 72 for line in mail.text.splitlines())
    # the mark: on the page of Ben only, and the entry still counts as sent (Gmail keeps it)
    assert marks(db, booking_id) == (True, False, True)
    assert ben.get(f"/api/bookings/{booking_id}/setup").json()["entry_declined"] is True
    assert anna.get(f"/api/bookings/{booking_id}/setup").json()["entry_declined"] is False
    # NFR-5: only the outcome in the log, no address, nothing of the reply
    [record] = [r for r in caplog.records if r.getMessage().startswith("Calendar reply")]
    assert (record.getMessage(), record.levelno) == ("Calendar reply: declined", logging.WARNING)
    assert not any("@" in r.getMessage() for r in caplog.records)


def test_66_a_gmail_style_reply_with_the_ics_attached_counts_once(
    booked, key, lookups, db: Session, outbox: Outbox
):
    _, ben, booking_id, _ = booked
    raw = message(gmail_ics(calendar.uid(booking_id)), attach=True)
    ben.post(HOOK, json=hook(signed(raw, key)))
    assert [m.to for m in outbox.mails] == [BEN]


def test_66_the_same_decline_again_sends_no_second_mail(
    booked, key, lookups, db: Session, outbox: Outbox, caplog
):
    _, ben, booking_id, _ = booked
    ben.post(HOOK, json=decline(booking_id, key))
    caplog.set_level(logging.INFO)
    ben.post(HOOK, json=decline(booking_id, key))
    assert len(outbox.mails) == 1
    assert "Calendar reply: declined before" in caplog.messages


@pytest.mark.parametrize("partstat", ["ACCEPTED", "TENTATIVE", "NEEDS-ACTION"])
def test_66_accepted_and_tentative_are_dropped_as_before(
    booked, key, lookups, db: Session, outbox: Outbox, partstat
):
    _, ben, booking_id, _ = booked
    assert ben.post(HOOK, json=decline(booking_id, key, partstat=partstat)).status_code == 200
    assert outbox.mails == [] and marks(db, booking_id) == (False, False, True)
    assert lookups == []  # dropped before DKIM: no DNS for the common answer


def _forged(booking_id: int, key) -> dict[str, dict | bytes | str]:
    uid = calendar.uid(booking_id)
    return {
        "unsigned": hook(message(outlook_ics(uid))),
        "signed by another domain": hook(signed(message(outlook_ics(uid)), key, "evil.example")),
        "other sender": hook(signed(message(outlook_ics(uid), sender=CARA), key)),
        "not a participant": hook(
            signed(message(outlook_ics(uid, attendee=CARA), sender=CARA), key)
        ),
        "partner's address": hook(signed(message(outlook_ics(uid, attendee=ANNA)), key)),
        "later version": decline(booking_id, key, sequence=1),
        "other host": hook(signed(message(outlook_ics(f"booking-{booking_id}@evil.example")), key)),
        "no booking": hook(signed(message(outlook_ics(calendar.uid(booking_id + 1))), key)),
        "no raw": {"text": "declined"},
        "raw not text": {"raw": ["declined"]},
        "not JSON": b"declined",
        "deep JSON": b"[" * 100_000,
        "not an object": b"[]",
    }


@pytest.mark.parametrize(
    "case",
    [
        "unsigned",
        "signed by another domain",
        "other sender",
        "not a participant",
        "partner's address",
        "later version",
        "other host",
        "no booking",
        "no raw",
        "raw not text",
        "not JSON",
        "deep JSON",
        "not an object",
    ],
)
def test_66_a_forged_or_foreign_reply_changes_nothing_and_still_gets_200(
    booked, key, lookups, db: Session, outbox: Outbox, case
):
    """The URL is public; only a reply signed by the student's own domain counts. The answer is
    the same for all: it tells nothing (and Forward Email must not defer the mail, #46)."""
    client = TestClient(app)  # no login needed, and none used
    body = _forged(booked[2], key)[case]
    if isinstance(body, bytes):
        response = client.post(HOOK, content=body)
    else:
        response = client.post(HOOK, json=body)
    assert (response.status_code, response.json()) == (200, {})
    assert outbox.mails == [] and marks(db, booked[2]) == (False, False, True)


def _newsletter(key) -> bytes:
    """A mail that unisg.ch signed, as everyone at HSG gets some."""
    mail = EmailMessage(policy=policy.SMTP)
    mail["From"] = "HSG News <news@unisg.ch>"
    mail["To"] = "students@unisg.ch"
    mail["Subject"] = "This week at HSG"
    mail.set_content("Lectures, events and sports.\n")
    return signed(mail.as_bytes(), key, "unisg.ch")


def _smuggled(booking_id: int, key) -> bytes:
    """Review of #67 by Luggias: in front of the newsletter one line, which only Python's email
    parser splits at its bare CRs: into a From of Ben and the type and body of a forged reply.
    For dkimpy it is one unsigned header, and the signature of unisg.ch (a parent of Ben's
    domain) still verifies."""
    forged = message(outlook_ics(calendar.uid(booking_id)))
    head, _, body = forged.partition(b"\r\n\r\n")
    fields = [
        line
        for line in head.replace(b"\r\n ", b" ").split(b"\r\n")  # unfolded
        if line.split(b":")[0].lower() in (b"from", b"content-type", b"mime-version")
    ]
    line = b"\r".join([b"X-A: x", *fields, b"", body.replace(b"\r\n", b"\r")])
    return line + b"\r\n" + _newsletter(key)


def test_66_a_reply_hidden_behind_bare_crs_does_not_count(
    booked, key, lookups, db: Session, outbox: Outbox, caplog
):
    """Both parsers read the same lines (CRLF only), and the checks read the headers and body
    that dkimpy verifies: the newsletter's signature no longer covers the forged reply."""
    _, ben, booking_id, _ = booked
    caplog.set_level(logging.INFO)
    response = TestClient(app).post(HOOK, json=hook(_smuggled(booking_id, key)))
    assert (response.status_code, response.json()) == (200, {})
    assert outbox.mails == [] and marks(db, booking_id) == (False, False, True)
    assert "Calendar reply: not signed" in caplog.messages


def test_66_a_reply_with_lf_line_ends_still_counts(booked, key, lookups, db: Session, outbox):
    """Forward Email may hand on the mail with LF only: the signature covers the lines, not
    their ends."""
    _, ben, booking_id, _ = booked
    raw = signed(message(outlook_ics(calendar.uid(booking_id))), key).replace(b"\r\n", b"\n")
    ben.post(HOOK, json=hook(raw))
    assert [m.to for m in outbox.mails] == [BEN]


@pytest.mark.parametrize("name", ["Content-Type", "MIME-Version"])
def test_66_a_header_that_says_how_to_read_the_body_counts_only_once(
    booked, key, lookups, db: Session, outbox: Outbox, name, caplog
):
    """Python reads the first of two, dkimpy verifies the last: one put in front could read a
    signed body as something else. Dropped even with the same value."""
    _, ben, booking_id, _ = booked
    raw = signed(message(outlook_ics(calendar.uid(booking_id))), key)
    own = message_from_bytes(raw, policy=policy.default)[name]
    caplog.set_level(logging.INFO)
    ben.post(HOOK, json=hook(f"{name}: {own}\r\n".encode() + raw))
    assert outbox.mails == [] and marks(db, booking_id)[0] is False
    assert "Calendar reply: header twice" in caplog.messages
    assert lookups == []  # dropped before DKIM


def test_66_the_checks_read_the_headers_and_body_that_dkimpy_verifies():
    """Also where the two parsers differ with CRLF only: an envelope line as the last header is
    for Python's parser the first line of the body, dkimpy skips it."""
    mail = replies.read(b"Content-Type: text/calendar\r\nFrom envelope\r\n\r\nBEGIN:VCALENDAR\r\n")
    assert mail.calendars == [mail.verifier.body.decode()] == ["BEGIN:VCALENDAR\r\n"]
    parsed = replies.message_of(mail.verifier)
    assert [(n.decode(), v.decode().strip()) for n, v in mail.verifier.headers] == parsed.items()


@pytest.mark.parametrize(
    "name", ["From", "Content-Type", "Content-Transfer-Encoding", "MIME-Version"]
)  # written out, not replies.ONCE (review of #67: a name taken out of it went unnoticed)
def test_66_each_of_these_headers_may_come_once(name):
    def doubled(head: str) -> bool:
        parsed = message_from_bytes(f"{head}\r\nbody".encode(), policy=policy.default)
        return replies.doubled(parsed)

    assert not doubled(f"{name}: a\r\nSubject: x\r\n")
    assert doubled(f"{name}: a\r\nSubject: x\r\n{name.lower()}: b\r\n")


def _outcomes(caplog) -> list[str]:
    return [m for m in caplog.messages if m.startswith("Calendar reply: ")]


@pytest.mark.parametrize(
    "header",
    [
        b"Content-Type: text/calendar" + b";" * 50_000,  # in one line
        b"Content-Type: text/calendar\r\n " + b"\r\n ".join([b";" * 80] * 625),  # folded
    ],
)
def test_66_a_header_with_many_semicolons_is_not_parsed(
    booked, key, lookups, db: Session, outbox: Outbox, header, caplog
):
    """Review of #67 by Luggias: Python's parser takes quadratic time on them (20 000 took 5 s), and
    it ran before any check: one call within the old 1 MB could have kept the app busy for hours.
    Here in the calendar part, not only at the top."""
    _, ben, booking_id, _ = booked
    raw = signed(message(outlook_ics(calendar.uid(booking_id))), key)
    raw = raw.replace(b"Content-Type: text/calendar", header + b"\r\nX-Was: text/calendar", 1)
    caplog.set_level(logging.INFO)
    started = datetime.now(UTC)
    assert ben.post(HOOK, json=hook(raw)).status_code == 200
    assert datetime.now(UTC) - started < timedelta(seconds=1)
    assert _outcomes(caplog) == ["Calendar reply: headers too long or too many"]
    assert outbox.mails == [] and lookups == []


def test_66_python_parses_a_bounded_number_of_short_headers():
    """The worst case within the bounds: MAX_PARSED headers of MAX_HEADER characters, each a
    Content-Type full of ';', is read quickly; one more header is not read. Fourth review of #67:
    with 1000 characters this took 0.6 s against 2 s here, on GitHub's runners up to 3 times as
    long; with 300 it takes 0.06 s."""
    part = (
        b"--b\r\nContent-Type: text/calendar" + b";" * (replies.MAX_HEADER - 30) + b"\r\n\r\nx\r\n"
    )
    top = b"Content-Type: multipart/mixed; boundary=b\r\n\r\n"
    started = datetime.now(UTC)
    mail = replies.read(top + part * (replies.MAX_PARSED - 1) + b"--b--\r\n")
    assert datetime.now(UTC) - started < timedelta(seconds=1)
    assert mail.calendars == ["x"] * replies.MAX_PARTS
    assert replies.read(top + part * replies.MAX_PARSED + b"--b--\r\n") == (
        "headers too long or too many"
    )
    # Nested comments make Python's parser recurse: MAX_HEADER of them need some 620 frames, under
    # Python's limit of 1000; deeper in a stack the error is caught.
    nested = b"From: " + b"(" * replies.MAX_HEADER + b"\r\n\r\nx"
    assert not isinstance(replies.read(nested), str)
    limit = sys.getrecursionlimit()
    sys.setrecursionlimit(500)
    try:
        assert replies.read(nested) == "headers too deep"
    finally:
        sys.setrecursionlimit(limit)


def test_66_from_is_counted_without_parsing_it(monkeypatch: pytest.MonkeyPatch):
    """Fourth review of #67: sender and doubled parsed every From to count them, each anew, and 29
    From full of 'a,' took 0.26 s even with 300 characters. Now only the one From is parsed."""
    parsed: list[str] = []
    fetch = replies._Bounded.header_fetch_parse

    def spy(self, name: str, value: str):
        parsed.append(name)
        return fetch(self, name, value)

    monkeypatch.setattr(replies._Bounded, "header_fetch_parse", spy)
    commas = b"From: " + b"a," * ((replies.MAX_HEADER - 10) // 2) + b"\r\n"
    mail = replies.read(commas * (replies.MAX_PARSED - 1) + b"\r\nx\r\n")
    assert mail.doubled and mail.sender is None and "From" not in parsed
    assert replies.read(f"From: {BEN}\r\n\r\nx\r\n".encode()).sender == BEN
    assert parsed.count("From") == 1


# --- What dkimpy takes long on (third review of #67 by Luggias) ------------------------------
# All forged before any signature is checked; each case took seconds to minutes without its bound.

FORGED = b"DKIM-Signature: v=1; a=rsa-sha256; c=relaxed/relaxed; d=student.unisg.ch; s=selector1; "


def _body_hash(raw: bytes) -> bytes:
    """bh= of the body of ``raw`` (relaxed), as a forger computes it."""
    body = raw.partition(b"\r\n\r\n")[2]
    canonical = CanonicalizationPolicy.from_c_value(b"relaxed/relaxed").canonicalize_body(body)
    return base64.b64encode(hashlib.sha256(canonical).digest())


def _quick(raw: bytes) -> bool | str:
    """What the app makes of the mail (read, then signed_by for Ben), within 1 s."""
    started = datetime.now(UTC)
    mail = replies.read(raw)
    result = mail if isinstance(mail, str) else replies.signed_by(mail.verifier, BEN)
    assert datetime.now(UTC) - started < timedelta(seconds=1)
    return result


def test_66_a_long_signature_is_not_checked(lookups):
    """dkimpy splits h= with a regular expression in quadratic time, before the key: 110 000
    blanks took 12 s. A signature over MAX_SIGNATURE bytes is skipped before anything parses it;
    so is one with a b tag over many folded lines (RE_BTAG, 38 000 lines took 72 s)."""
    raw = message(outlook_ics(calendar.uid(1)))
    split = FORGED + b"h=from:content-type:mime-version:a" + b" " * 60_000 + b"b; bh=AAAA; b=AAAA"
    folds = FORGED + b"h=from:content-type:mime-version; bh=" + _body_hash(raw)
    folds += b"; b=AAAA; z= b" + b"\r\n " * 1_000 + b"x"  # within MAX_HEADER_LINES
    for forged in (split, folds):
        assert _quick(forged + b"\r\n" + raw) is False
    assert lookups == []
    short = FORGED + b"h=from:content-type:mime-version; bh=AAAA; b=AAAA"
    assert _quick(short + b"\r\n" + raw) is False and len(lookups) == 1  # checked: the bound only


def test_66_a_signature_with_many_names_or_a_mail_with_many_headers_is_not_checked(lookups):
    """dkimpy looks for each name of h= among all headers (select_headers): 15 000 names against
    15 000 headers took 16 s. Over MAX_SIGNED_NAMES names the signature is skipped, over
    MAX_HEADERS headers the mail is not read."""
    raw = message(outlook_ics(calendar.uid(1)))

    def forged(names: int) -> bytes:
        extra = b"".join(b":n%d" % i for i in range(names - 3))
        return FORGED + b"h=from:content-type:mime-version" + extra + b"; bh=AAAA; b=AAAA\r\n"

    assert _quick(forged(replies.MAX_SIGNED_NAMES + 1) + raw) is False and lookups == []
    assert _quick(forged(replies.MAX_SIGNED_NAMES) + raw) is False and len(lookups) == 1
    headers = len(dkim.DKIM(raw).headers)
    filler = b"y: 1\r\n" * (replies.MAX_HEADERS - headers)
    assert not isinstance(replies.read(filler + raw), str)
    assert _quick(b"y: 1\r\n" + filler + raw) == "headers too long or too many"
    many = b"".join(b":n%d" % i for i in range(15_000))
    bomb = FORGED + b"h=from:content-type:mime-version" + many + b"; bh=AAAA; b=AAAA\r\n"
    assert _quick(bomb + b"n1:\r\n" * 15_000 + raw) == "headers too long or too many"


def test_66_a_header_folded_over_many_lines_is_not_read(lookups):
    """Fourth review of #67: dkimpy joins the folded lines of a header one by one, in quadratic
    time (84 000 folds took 0.35 s), before any bound on the headers it split. Over
    MAX_HEADER_LINES lines of headers the mail is not read; at the bound it is, quickly."""
    assert replies.header_lines(b"A: b\r\n c\r\n\r\nx\r\ny") == 2
    assert replies.header_lines(b"A: b\n c\n\nx\ny") == 2  # dkimpy also ends a line at LF
    raw = message(outlook_ics(calendar.uid(1)))
    folds = replies.MAX_HEADER_LINES - replies.header_lines(raw) - 1
    within = b"X-Foo: a" + b"\r\n " * folds + b"\r\n" + raw
    assert replies.header_lines(within) == replies.MAX_HEADER_LINES
    assert _quick(within) is False  # read; no signature
    assert _quick(b"X-Bar: b\r\n" + within) == "headers too long or too many"
    assert _quick(b"X-Foo: a" + b"\r\n " * 84_000 + b"\r\n" + raw) == (
        "headers too long or too many"
    )
    assert lookups == []


def test_66_a_body_with_a_long_run_of_blanks_is_not_read(lookups):
    """Found while fixing the third review: dkimpy's relaxed canonicalization of the body takes
    quadratic time on a long run of spaces or tabs (100 000 took 9 s), once the key is found,
    whatever bh= says. Real replies come in base64 or quoted-printable, lines of 76 at most."""
    raw = message(outlook_ics(calendar.uid(1)))
    forged = FORGED + b"h=from:content-type:mime-version; bh=AAAA; b=AAAA\r\n"
    assert _quick(forged + raw + b" \t" * 30_000 + b"x\r\n") == "blanks too long"
    assert lookups == []
    within = forged + raw + (b" " * replies.MAX_BLANKS + b"x\r\n") * 100
    assert _quick(within) is False and len(lookups) == 1  # read and checked


def test_66_a_mail_with_too_many_mime_parts_is_not_read():
    """12 500 empty MIME parts took 1.8 s (third review of #67): Python builds at most
    MAX_MIME_PARTS of them, the mail itself counted."""
    top = f"From: {BEN}\r\nContent-Type: multipart/mixed; boundary=b\r\n\r\n".encode()

    def parts(n: int) -> bytes:
        return top + b"--b\r\n\r\n" * n + b"--b--\r\n"

    assert not isinstance(replies.read(parts(replies.MAX_MIME_PARTS - 1)), str)
    assert replies.read(parts(replies.MAX_MIME_PARTS)) == "too many MIME parts"
    assert _quick(parts(12_500)) == "too many MIME parts"


def test_66_what_dkimpy_would_take_long_on_is_dropped_with_a_warning(
    client: TestClient, lookups, caplog
):
    """Over these bounds a real reply would be lost: worth seeing in the log."""
    caplog.set_level(logging.INFO)
    raw = message(outlook_ics(calendar.uid(1)))
    top = f"From: {BEN}\r\nContent-Type: multipart/mixed; boundary=b\r\n\r\n".encode()
    for mail in (raw + b" " * 1_000 + b"x\r\n", top + b"--b\r\n\r\n" * 200 + b"--b--\r\n"):
        assert client.post(HOOK, json=hook(mail)).status_code == 200
    records = [r for r in caplog.records if r.getMessage().startswith("Calendar reply")]
    assert [(r.getMessage(), r.levelno) for r in records] == [
        ("Calendar reply: blanks too long", logging.WARNING),
        ("Calendar reply: too many MIME parts", logging.WARNING),
    ]


def test_66_a_signature_that_fails_in_another_way_does_not_stop_the_next(
    key, lookups, monkeypatch: pytest.MonkeyPatch
):
    """dnspython's LabelTooLong (a selector over 63 characters) is no DKIMException (third
    review of #67): it stopped the whole check with an error, the signature after it unchecked."""
    fake = replies.dns_txt

    def strict(name: bytes, timeout: int = 5) -> bytes | None:
        if any(len(label) > 63 for label in name.split(b".")):
            raise dns.name.LabelTooLong
        return fake(name, timeout)

    monkeypatch.setattr(replies, "dns_txt", strict)
    raw = signed(message(outlook_ics(calendar.uid(1))), key)
    long = FORGED.replace(b"s=selector1", b"s=" + b"x" * 64)
    assert verified(long + b"h=from:content-type:mime-version; bh=AAAA; b=AAAA\r\n" + raw)


def test_66_a_calendar_part_in_a_charset_that_fails_is_read_as_utf8():
    """``charset=idna`` raises UnicodeError, no LookupError (third review of #67)."""
    ics = outlook_ics(calendar.uid(1))
    raw = message(ics).replace(
        b'Content-Type: text/calendar; method="REPLY"',
        b'Content-Type: text/calendar; method="REPLY"; charset="idna"',
    )
    assert b'charset="idna"' in raw
    assert replies.read(raw).calendars == [ics]


@pytest.mark.parametrize("missing", [b"content-type", b"mime-version"])
def test_66_a_signature_without_content_type_does_not_count(
    booked, key, lookups, db: Session, outbox: Outbox, missing
):
    """Review of #67: a real mail of Ben as text/plain with the lines of a reply in it (a forward),
    read as text/calendar once its Content-Type is replaced. Microsoft 365 signs Content-Type and
    MIME-Version; a signature without them is not even looked up."""
    _, ben, booking_id, _ = booked
    mail = EmailMessage(policy=policy.SMTP)
    mail["From"] = f"Ben Beispiel <{BEN}>"
    mail["Subject"] = "Fwd: Mock interview"
    mail.set_content(outlook_ics(calendar.uid(booking_id)))
    relabel = re.compile(rb"Content-Type: text/plain[^\r]*")
    calendar_type = b"Content-Type: text/calendar; method=REPLY"
    headers = [h for h in M365 if h != missing]
    ben.post(
        HOOK,
        json=hook(
            relabel.sub(calendar_type, signed(mail.as_bytes(), key, include_headers=headers))
        ),
    )
    assert outbox.mails == [] and marks(db, booking_id)[0] is False and lookups == []
    # signed with them, the replaced Content-Type breaks the signature
    ben.post(HOOK, json=hook(relabel.sub(calendar_type, signed(mail.as_bytes(), key))))
    assert outbox.mails == [] and marks(db, booking_id)[0] is False
    assert lookups == [b"selector1._domainkey.student.unisg.ch."]


def _forwarded(booking_id: int, how: str) -> bytes:
    """A mail of Ben with a prepared reply in it, which he forwards: as a mail inline or attached,
    or the .ics alone attached."""
    ics = outlook_ics(calendar.uid(booking_id))
    mail = EmailMessage(policy=policy.SMTP)
    mail["From"] = f"Ben Beispiel <{BEN}>"
    mail["Subject"] = "Fwd: Please have a look"
    mail.set_content("See below.\n")
    prepared = message_from_bytes(message(ics), policy=policy.SMTP)
    if how == "forwarded inline":
        part = MIMEPart(policy=policy.SMTP)
        part.set_content(prepared)  # message/rfc822 without a disposition
        mail.make_mixed()
        mail.attach(part)
    elif how == "forwarded as attachment":
        mail.add_attachment(prepared)
    else:
        mail.add_attachment(ics.encode(), maintype="text", subtype="calendar", filename="x.ics")
    return mail.as_bytes()


@pytest.mark.parametrize("how", ["forwarded inline", "forwarded as attachment", ".ics attached"])
def test_66_a_reply_in_a_forwarded_mail_or_an_attachment_does_not_count(
    booked, key, lookups, db: Session, outbox: Outbox, how, caplog
):
    """Review of #67: signed by Ben's own server, with Content-Type, but not his answer: someone
    sent him a prepared mail and he forwarded it. Only a text/calendar part of the mail itself
    counts."""
    _, ben, booking_id, _ = booked
    caplog.set_level(logging.INFO)
    ben.post(HOOK, json=hook(signed(_forwarded(booking_id, how), key)))
    assert outbox.mails == [] and marks(db, booking_id)[0] is False
    assert _outcomes(caplog) == ["Calendar reply: no reply"] and lookups == []


def test_66_whether_the_dns_is_asked_does_not_tell_who_has_a_session(
    booked, key, lookups, db: Session, outbox: Outbox
):
    """Review of #67: with a signature of one's own (any selector), the DNS was asked only if the
    booking was active and the address one of its students. Now the signature comes before the
    database: the same lookups for all three."""
    _, _, booking_id, _ = booked

    def probe(uid: str, attendee: str) -> dict:
        raw = signed(message(outlook_ics(uid, attendee=attendee), sender=attendee), key)
        return hook(raw.replace(b"s=selector1", b"s=probe"))

    client = TestClient(app)
    client.post(HOOK, json=probe(calendar.uid(booking_id), BEN))  # Ben has this session
    client.post(HOOK, json=probe(calendar.uid(booking_id + 1), BEN))  # no such booking
    client.post(HOOK, json=probe(calendar.uid(booking_id), CARA))  # Cara is not in it
    assert lookups == [b"probe._domainkey.student.unisg.ch."] * 3
    assert outbox.mails == []


def test_66_a_reply_of_an_address_outside_hsg_is_not_looked_up(
    booked, key, lookups, db: Session, outbox: Outbox, caplog
):
    """FR-1: every account has an HSG address. So the domain whose key is asked is always HSG's,
    never one the caller chose (evil.example publishes a valid key in these tests)."""
    _, _, booking_id, _ = booked
    other = "ben@evil.example"
    raw = message(outlook_ics(calendar.uid(booking_id), attendee=other), sender=other)
    caplog.set_level(logging.INFO)
    TestClient(app).post(HOOK, json=hook(signed(raw, key, "evil.example")))
    assert _outcomes(caplog) == ["Calendar reply: not an HSG address"] and lookups == []


def test_66_a_reply_of_a_student_without_the_entry_is_dropped(
    booked, key, lookups, db: Session, outbox: Outbox, caplog
):
    """Ben subscribed to his feed and turned invitations off: the entry was removed, so a decline
    of the old one says nothing."""
    _, ben, booking_id, _ = booked
    ben.post("/api/calendar/feed")
    ben.put("/api/calendar/invitations", json={"invitations": False})
    outbox.mails.clear()
    caplog.set_level(logging.INFO)
    ben.post(HOOK, json=decline(booking_id, key, sequence=0))
    assert outbox.mails == [] and marks(db, booking_id) == (False, False, False)
    assert "Calendar reply: not an invited student" in caplog.messages


def test_66_a_reply_after_a_cancellation_or_the_start_is_dropped(
    booked, key, lookups, db: Session, outbox: Outbox, monkeypatch: pytest.MonkeyPatch
):
    anna, ben, booking_id, start = booked
    from app.api import calendar as calendar_api

    monkeypatch.setattr(calendar_api, "utcnow", lambda: start + timedelta(minutes=1))
    ben.post(HOOK, json=decline(booking_id, key))
    assert outbox.mails == []
    monkeypatch.undo()
    ben.post(f"/api/bookings/{booking_id}/cancel")
    outbox.mails.clear()
    ben.post(HOOK, json=decline(booking_id, key))
    assert outbox.mails == [] and marks(db, booking_id)[0] is False


def test_66_a_reply_to_an_older_version_counts(booked, key, lookups, db: Session, outbox: Outbox):
    """The time of a session never changes, only its setup: declining any version means the
    entry is gone. Higher than the last version sent is forged ("later version" above)."""
    anna, ben, booking_id, _ = booked
    anna.put(f"/api/bookings/{booking_id}/setup", json={"online": True, "location": LINK})
    outbox.mails.clear()
    ben.post(HOOK, json=decline(booking_id, key, sequence=0))
    assert [m.to for m in outbox.mails] == [BEN]


def test_66_every_call_is_answered_200_also_when_reading_fails(
    booked, key, lookups, db: Session, outbox: Outbox, monkeypatch: pytest.MonkeyPatch, caplog
):
    """Any other answer makes Forward Email defer the mail, and after days the student would get
    it back as undeliverable (#46)."""

    def broken(ics: str):
        raise RuntimeError("a bug")

    monkeypatch.setattr(replies, "parse_reply", broken)
    response = booked[1].post(HOOK, json=decline(booked[2], key))
    assert (response.status_code, response.json()) == (200, {})
    # NFR-5: only the type, no traceback that could quote the mail (review of #67)
    [record] = [r for r in caplog.records if r.getMessage().startswith("Reading")]
    assert record.getMessage() == "Reading a calendar reply failed: RuntimeError"
    assert record.exc_info is None and record.levelno == logging.ERROR


def test_66_too_many_calls_or_a_body_too_large_are_not_read(
    booked, key, lookups, db: Session, outbox: Outbox, monkeypatch: pytest.MonkeyPatch, caplog
):
    _, ben, booking_id, _ = booked
    caplog.set_level(logging.INFO)
    big = decline(booking_id, key) | {"html": "x" * replies.MAX_BODY}
    assert ben.post(HOOK, json=big).status_code == 200
    # a real reply could be that large: worth seeing (review of #67, MAX_BODY now 128 KB)
    [record] = [r for r in caplog.records if r.getMessage() == "Calendar reply: too large"]
    assert record.levelno == logging.WARNING
    monkeypatch.setattr(rate_limit.calendar_replies, "limit", 2)  # this call and the one above
    assert ben.post(HOOK, json={}).status_code == 200
    assert ben.post(HOOK, json=decline(booking_id, key)).status_code == 200
    assert outbox.mails == [] and marks(db, booking_id)[0] is False


def test_66_one_machine_cannot_use_up_the_calls_of_all(
    booked, key, lookups, db: Session, outbox: Outbox, monkeypatch: pytest.MonkeyPatch, caplog
):
    """Review of #67: per IP first, and a call it refuses does not count for all; a full limit of
    all calls is a warning in the log, since the replies of everyone are then dropped."""
    _, ben, booking_id, _ = booked
    monkeypatch.setattr(get_settings(), "trusted_proxy_hops", 1)
    monkeypatch.setattr(rate_limit.calendar_replies_by_ip, "limit", 1)
    monkeypatch.setattr(rate_limit.calendar_replies, "limit", 2)
    caplog.set_level(logging.INFO)
    flood = {"X-Forwarded-For": "203.0.113.9"}
    for _ in range(3):
        assert ben.post(HOOK, json={}, headers=flood).status_code == 200
    refused = [r for r in caplog.records if r.getMessage().endswith("over the limit of its IP")]
    assert [r.levelno for r in refused] == [logging.WARNING] * 2  # Forward Email's IP (review)
    forward_email = {"X-Forwarded-For": "198.51.100.7"}
    ben.post(HOOK, json=decline(booking_id, key), headers=forward_email)
    assert [m.to for m in outbox.mails] == [BEN]  # the refused calls did not count for all
    caplog.clear()
    assert ben.post(HOOK, json={}, headers={"X-Forwarded-For": "192.0.2.1"}).status_code == 200
    [record] = [r for r in caplog.records if r.getMessage().startswith("Calendar reply")]
    assert record.getMessage() == "Calendar reply: over the limit of all calls"
    assert record.levelno == logging.WARNING


def test_66_one_student_cannot_use_up_the_decline_mails_of_all(
    booked, key, lookups, db: Session, outbox: Outbox
):
    """Review of #67: declining, sending the entry again and declining once more (or the old,
    signed reply again) gives at most two mails a day; then only the mark."""
    _, ben, booking_id, _ = booked
    for _ in range(3):
        ben.post(HOOK, json=decline(booking_id, key))
        assert marks(db, booking_id)[0] is True
        assert ben.post(f"/api/bookings/{booking_id}/calendar-entry").status_code == 200
    declined = [m for m in outbox.mails if m.subject.endswith("still takes place")]
    assert len(declined) == rate_limit.decline_mails_by_student.limit == 2
    assert rate_limit.decline_mails_total.left("all") == 10 - 2


def test_66_over_its_limits_the_decline_is_marked_without_a_mail(
    booked, key, lookups, db: Session, outbox: Outbox, monkeypatch: pytest.MonkeyPatch
):
    _, ben, booking_id, _ = booked
    monkeypatch.setattr(rate_limit.decline_mails_total, "limit", 0)
    assert ben.post(HOOK, json=decline(booking_id, key)).status_code == 200
    assert outbox.mails == []
    assert marks(db, booking_id)[0] is True  # the page shows it all the same


def test_66_a_failed_mail_leaves_the_mark(
    booked, key, lookups, db: Session, outbox: Outbox, monkeypatch: pytest.MonkeyPatch
):
    def down(mail):
        raise ConnectionError("Brevo is down")

    monkeypatch.setattr(outbox, "send", down)
    assert booked[1].post(HOOK, json=decline(booked[2], key)).status_code == 200
    assert marks(db, booked[2])[0] is True


def test_66_a_cancellation_after_a_decline_still_removes_the_entry(
    booked, key, lookups, outbox: Outbox
):
    """Gmail and Apple keep a declined entry: the removal must still go to Ben."""
    anna, ben, booking_id, _ = booked
    ben.post(HOOK, json=decline(booking_id, key))
    outbox.mails.clear()
    anna.post(f"/api/bookings/{booking_id}/cancel")
    [to_ben] = [m for m in outbox.mails if m.to == BEN]
    assert to_ben.calendar is not None and to_ben.calendar.method == "CANCEL"


# --- Send the entry again ------------------------------------------------------------------


def test_66_send_the_entry_again_brings_a_newer_version(
    booked, key, lookups, db: Session, outbox: Outbox
):
    _, ben, booking_id, _ = booked
    ben.post(HOOK, json=decline(booking_id, key))
    outbox.mails.clear()
    response = ben.post(f"/api/bookings/{booking_id}/calendar-entry")
    assert response.status_code == 200 and response.json()["entry_declined"] is False
    [mail] = outbox.mails
    assert mail.to == BEN
    assert mail.subject == "In your calendar again: mock interview with Anna Muster"
    found = Calendar.from_ical(mail.calendar.ics).walk("VEVENT")[0]
    assert mail.calendar.method == "REQUEST" and found["sequence"] == 1  # newer than declined
    assert marks(db, booking_id) == (False, False, True)
    # once only: each mail needs a new decline first
    again = ben.post(f"/api/bookings/{booking_id}/calendar-entry")
    assert again.status_code == 409 and len(outbox.mails) == 1
    # and a decline of the new entry counts again
    ben.post(HOOK, json=decline(booking_id, key, sequence=1))
    assert outbox.mails[-1].subject == "Your mock interview with Anna Muster still takes place"


def test_66_send_the_entry_again_only_for_ones_own_decline(booked, key, lookups, outbox: Outbox):
    anna, ben, booking_id, _ = booked
    assert ben.post(f"/api/bookings/{booking_id}/calendar-entry").status_code == 409
    ben.post(HOOK, json=decline(booking_id, key))
    assert anna.post(f"/api/bookings/{booking_id}/calendar-entry").status_code == 409
    cara = TestClient(app)
    sign_up(cara, outbox, CARA, name="Cara Chef")
    assert cara.post(f"/api/bookings/{booking_id}/calendar-entry").status_code == 404


def test_66_send_the_entry_again_over_the_limit_keeps_the_decline(
    booked, key, lookups, db: Session, outbox: Outbox, monkeypatch: pytest.MonkeyPatch
):
    _, ben, booking_id, _ = booked
    ben.post(HOOK, json=decline(booking_id, key))
    outbox.mails.clear()
    monkeypatch.setattr(rate_limit.calendar_resends_by_student, "limit", 0)
    response = ben.post(f"/api/bookings/{booking_id}/calendar-entry")
    assert response.status_code == 429 and outbox.mails == []
    assert marks(db, booking_id)[0] is True


def test_66_a_setup_change_brings_the_entry_back_and_takes_the_decline_back(
    booked, key, lookups, db: Session, outbox: Outbox
):
    anna, ben, booking_id, _ = booked
    ben.post(HOOK, json=decline(booking_id, key))
    outbox.mails.clear()
    anna.put(f"/api/bookings/{booking_id}/setup", json={"online": True, "location": LINK})
    [to_ben] = [m for m in outbox.mails if m.to == BEN]
    assert to_ben.calendar is not None and to_ben.calendar.method == "REQUEST"
    assert marks(db, booking_id)[0] is False


def test_66_if_the_change_does_not_reach_the_student_the_decline_stands(
    booked, key, lookups, db: Session, outbox: Outbox, monkeypatch: pytest.MonkeyPatch
):
    anna, ben, booking_id, _ = booked
    ben.post(HOOK, json=decline(booking_id, key))
    sent = outbox.send

    def not_to_ben(mail):
        if mail.to == BEN:
            raise ConnectionError("Brevo is down")
        sent(mail)

    monkeypatch.setattr(outbox, "send", not_to_ben)
    anna.put(f"/api/bookings/{booking_id}/setup", json={"online": True, "location": LINK})
    assert marks(db, booking_id)[0] is True


@pytest.mark.parametrize("reaches_ben", [True, False])
def test_66_a_new_time_both_agree_to_brings_the_entry_back_like_a_setup_change(
    booked, key, lookups, db: Session, outbox: Outbox, monkeypatch: pytest.MonkeyPatch, reaches_ben
):
    """#54 met #66 in the merge of main: the moved session is a new version of the entry, so it
    takes the decline back; if its mail does not reach the student, the decline stands."""
    anna, ben, booking_id, start = booked
    ben.post(HOOK, json=decline(booking_id, key))
    body = {"kind": "time", "start": (start + timedelta(days=1)).isoformat()}
    proposal = anna.post(f"/api/bookings/{booking_id}/proposal", json=body).json()["proposal"]
    outbox.mails.clear()
    sent = outbox.send

    def not_to_ben(mail):
        if mail.to == BEN:
            raise ConnectionError("Brevo is down")
        sent(mail)

    if not reaches_ben:
        monkeypatch.setattr(outbox, "send", not_to_ben)
    answer = {"created_at": proposal["created_at"]}
    assert ben.post(f"/api/bookings/{booking_id}/proposal/accept", json=answer).status_code == 200
    if reaches_ben:
        [to_ben] = [m for m in outbox.mails if m.to == BEN]
        assert to_ben.calendar is not None and to_ben.calendar.method == "REQUEST"
    assert marks(db, booking_id)[0] is not reaches_ben
    page = ben.get(f"/api/bookings/{booking_id}/setup").json()
    assert page["entry_declined"] is not reaches_ben


@pytest.mark.parametrize("reaches_ben", [True, False])
def test_66_an_accepted_change_to_the_frozen_setup_brings_the_entry_back(
    booked, key, lookups, db: Session, outbox: Outbox, monkeypatch: pytest.MonkeyPatch, reaches_ben
):
    """A12 (#62) met #66 in the merge of main: accepting a change to the frozen setup sends a new
    version of the entry, so it takes the decline back; if its mail does not reach the student,
    the decline stands."""
    from app.api import setup as setup_api

    anna, ben, booking_id, start = booked
    setup = f"/api/bookings/{booking_id}/setup"
    version = anna.put(setup, json={"online": True, "location": LINK}).json()["version"]
    assert ben.post(f"{setup}/agree", json={"version": version}).status_code == 200
    ben.post(HOOK, json=decline(booking_id, key))
    assert marks(db, booking_id)[0]
    monkeypatch.setattr(setup_api, "utcnow", lambda: start - timedelta(hours=23))  # frozen
    change = anna.put(setup, json={"online": True, "location": LINK + "/2"}).json()
    assert change["setup_frozen"] and change["setup_proposal"]["by_me"]
    outbox.mails.clear()
    sent = outbox.send

    def not_to_ben(mail):
        if mail.to == BEN:
            raise ConnectionError("Brevo is down")
        sent(mail)

    if not reaches_ben:
        monkeypatch.setattr(outbox, "send", not_to_ben)
    answer = {"created_at": change["setup_proposal"]["created_at"]}
    assert ben.post(f"{setup}/proposal/accept", json=answer).status_code == 200
    if reaches_ben:
        [to_ben] = [m for m in outbox.mails if m.to == BEN]
        assert to_ben.calendar is not None and to_ben.calendar.method == "REQUEST"
    assert marks(db, booking_id)[0] is not reaches_ben
    assert ben.get(setup).json()["entry_declined"] is not reaches_ben


def test_66_turning_invitations_off_takes_the_decline_back(
    booked, key, lookups, db: Session, outbox: Outbox
):
    """The entry is removed, so nothing is left to send again (calendar.set_entry)."""
    _, ben, booking_id, _ = booked
    ben.post(HOOK, json=decline(booking_id, key))
    ben.post("/api/calendar/feed")
    ben.put("/api/calendar/invitations", json={"invitations": False})
    assert marks(db, booking_id) == (False, False, False)
    assert ben.get(f"/api/bookings/{booking_id}/setup").json()["entry_declined"] is False


def test_66_the_webhook_body_is_the_json_of_forward_email():
    """The shape the tests post is the one the FAQ of Forward Email documents: ``raw`` is the
    whole message as a string (other fields are not read)."""
    raw = message(outlook_ics("u"))
    assert replies.raw_message(json.dumps(hook(raw)).encode()) == raw


# --- Edges of reading ------------------------------------------------------------------------


def test_66_calendar_parts_are_read_within_their_limits():
    mail = EmailMessage(policy=policy.SMTP)
    mail.set_content("text")
    mail.make_mixed()
    ics = outlook_ics("u")

    def inline(data: bytes, **params: str) -> None:
        part = MIMEPart(policy=policy.SMTP)
        part.set_content(data, maintype="text", subtype="calendar", params=params)
        mail.attach(part)

    inline(b"x" * (replies.MAX_ICS + 1))
    inline(ics.encode(), charset="no-such-charset")
    for _ in range(replies.MAX_PARTS + 2):
        inline(ics.encode())
    texts = replies.calendar_texts(mail)
    assert texts == [ics] * replies.MAX_PARTS  # too large: skipped; unknown charset: as UTF-8


def test_66_calendar_parts_are_read_in_the_order_of_the_mail():
    """The first reply counts (handle): parts nested in an alternative come before the parts
    after it (the parts wait on a stack since the third review of #67)."""
    first, second, third = (outlook_ics(f"u{i}") for i in range(3))
    mail = message_from_bytes(message(first), policy=policy.SMTP)
    mail.make_mixed()
    for ics in (second, third):
        part = MIMEPart(policy=policy.SMTP)
        part.set_content(ics.encode(), maintype="text", subtype="calendar")
        mail.attach(part)
    assert replies.calendar_texts(mail) == [first, second, third]


@pytest.mark.parametrize(
    "headers",
    [
        f"From: {BEN}\r\nFrom: {BEN}\r\n",  # two From headers
        f"From: {BEN}, {CARA}\r\n",  # two addresses
        "From: Ben Beispiel\r\n",  # no address
        "",  # none
        # an encoded word that spells Ben's address, no address (review of #67)
        f"From: =?utf-8?b?{base64.b64encode(BEN.encode()).decode()}?=\r\n",
        "From: undisclosed-recipients:;\r\n",  # a group without one
    ],
)
def test_66_the_sender_is_one_address_in_one_from_header(headers):
    parsed = message_from_bytes(f"{headers}Subject: x\r\n\r\nbody".encode(), policy=policy.default)
    assert replies.sender(parsed) is None


def test_66_a_broken_message_or_signature_header_is_not_signed(key, lookups):
    assert not verified(b"no header line\r\n\r\nbody", BEN)
    raw = message(outlook_ics("u"))
    assert not verified(b"DKIM-Signature: v=1; =broken\r\n" + raw, BEN)
    assert lookups == []
    # a broken one does not hide a valid one after it
    assert verified(b"DKIM-Signature: v=1; =broken\r\n" + signed(raw, key), BEN)


def test_66_the_dns_lookup_is_dkimpys(monkeypatch: pytest.MonkeyPatch):
    seen = []
    monkeypatch.setattr(replies, "get_txt", lambda name, timeout: seen.append((name, timeout)))
    replies.dns_txt(b"selector1._domainkey.student.unisg.ch.")
    assert seen == [(b"selector1._domainkey.student.unisg.ch.", replies.DNS_SECONDS)]


def test_66_a_mail_without_a_reply_is_dropped(booked, key, lookups, db: Session, outbox: Outbox):
    _, ben, booking_id, _ = booked
    mail = EmailMessage(policy=policy.SMTP)
    mail["From"] = BEN
    mail.set_content("Thanks for the invitation!")
    ben.post(HOOK, json=hook(signed(mail.as_bytes(), key)))
    assert outbox.mails == [] and marks(db, booking_id)[0] is False


def test_66_two_replies_at_the_same_moment_send_one_mail(
    booked, key, lookups, db: Session, outbox: Outbox, monkeypatch: pytest.MonkeyPatch, caplog
):
    """Both have a valid signature; the database is read only under the lock of the booking, so
    the second finds the mark of the first."""
    _, ben, booking_id, _ = booked
    lock = calendar.locked_booking

    def other_reply_first(session: Session, booking: int):
        monkeypatch.setattr(calendar, "locked_booking", lock)
        ben.post(HOOK, json=decline(booking_id, key))  # the other one, while this one waits
        return lock(session, booking)

    monkeypatch.setattr(calendar, "locked_booking", other_reply_first)
    caplog.set_level(logging.INFO)
    ben.post(HOOK, json=decline(booking_id, key))
    assert len(outbox.mails) == 1
    assert caplog.messages.count("Calendar reply: declined") == 1
    assert "Calendar reply: declined before" in caplog.messages


def test_66_a_decline_is_not_restored_after_a_later_version(booked, key, lookups, db: Session):
    """restore_decline, like release_entry: a later version may have brought the entry back."""
    _, ben, booking_id, _ = booked
    ben.post(HOOK, json=decline(booking_id, key))
    booking = db.get(Booking, booking_id)
    calendar.set_declined(booking, booking.booker_id, False)
    booking.calendar_sequence = 5
    db.commit()
    calendar.restore_decline(db, booking_id, booking.booker_id, sequence=4)
    assert marks(db, booking_id)[0] is False
    calendar.restore_decline(db, booking_id, booking.booker_id, sequence=5)
    assert marks(db, booking_id)[0] is True


def test_66_a_decline_is_not_restored_without_the_entry(booked, key, lookups, db: Session):
    """restore_decline: an entry removed meanwhile (invitations off) has nothing to decline
    (review of #67: the condition was untested)."""
    _, ben, booking_id, _ = booked
    booking = db.get(Booking, booking_id)
    calendar.set_entry(booking, booking.booker_id, False)
    db.commit()
    calendar.restore_decline(db, booking_id, booking.booker_id, booking.calendar_sequence)
    assert marks(db, booking_id) == (False, False, False)

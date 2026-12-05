"""Replies to calendar invitations (#66, after #46 and #48).

Outlook, Gmail and Apple send an answer to the organiser of an invitation, ``noreply@``, even with
RSVP=FALSE. Since #48 Forward Email, the MX of the domain, accepted and dropped them. Now it posts
them to ``POST /api/calendar/replies`` (TXT record in the runbook). One answer matters: «declined».
Outlook then removes the entry and its reminder, and the student may think the session is
cancelled. They get one mail that it still takes place (cancel on Sankt Ready, FR-10), and the
session page offers to send the entry again. «Accepted», «tentative» and everything else are
dropped as before. A reply never cancels a session: a click in the calendar is no cancellation
under FR-10.

The calendar entry stays marked as sent (``calendar.has_entry``): Gmail and Apple keep a declined
entry, and a cancellation must still remove it; in Outlook the removal finds nothing, which does
no harm.

**Only the student's own mail server can make a reply count.** The webhook URL is public (it stands
in the TXT record), and Forward Email signs webhooks only on a paid plan. A reply counts for one
student only if all of this holds, in this order (the cheap checks first):

- the mail has an iCalendar part with METHOD:REPLY, one VEVENT and one ATTENDEE;
- its UID is a booking of this app (``calendar.uid``), active and not started, and its SEQUENCE is
  not higher than the last version sent;
- the ATTENDEE is the address of one of the two students, who got the entry by mail;
- the From header is that same address, and no header that says how to read the body comes twice;
- the raw mail carries a valid DKIM signature of the domain of that address, or of a parent domain
  (``student.unisg.ch`` signs as itself, Gmail as ``gmail.com``), which covers From and the whole
  body (no ``l=``). Its key is looked up in DNS only now, and only for that domain.

These checks read the very headers and body that dkimpy verifies (``read``, review of #67 by
Luggias): before, Python's email parser also ended a line at a bare CR, dkimpy only at LF, and one
line in front of any mail that unisg.ch signed hid a From and a forged reply from the signature.

Every call is answered 200, also when it is dropped or fails: anything else makes Forward Email
defer the mail, and after days the sender's server would bounce it (#46). NFR-5: nothing of the
reply is stored or logged; only the mark on the booking (``calendar.set_declined``) and the outcome
(``handle``) remain.

Not parsed with icalendar: four properties of one component are read by a small parser of content
lines (RFC 5545, 3.1), which takes linear time on any input and expands nothing.
"""

import json
import logging
import re
from dataclasses import dataclass
from datetime import datetime
from email import message_from_bytes, policy
from email.message import Message
from email.utils import getaddresses

import dkim
from dkim.dnsplug import get_txt
from dkim.util import InvalidTagValueList, parse_tag_value
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import release
from app.models import Booking, BookingStatus, Slot
from app.services import calendar, rate_limit, rules
from app.services.email import EmailSender, entry_declined_mail

log = logging.getLogger(__name__)

MAX_BODY = 1_000_000  # bytes of one webhook call; a reply with its invitation is a few KB
MAX_PARTS = 5  # iCalendar parts of one mail that are read (Gmail sends two, Outlook one)
MAX_ICS = 64_000  # bytes of one iCalendar part
MAX_SIGNATURES = 3  # aligned DKIM signatures that are checked, each with a DNS lookup
DNS_SECONDS = 5

UID = re.compile(r"booking-([0-9]{1,9})@[^\s@]+")
SEQUENCE = re.compile(r"[0-9]{1,9}")
LINE_END = re.compile(rb"\r\n|\r|\n")
# Python reads the first of two, dkimpy verifies the last (from the bottom, RFC 6376, 5.4.2): one
# put in front could make a signed body read as something else.
ONCE = ("From", "Content-Type", "Content-Transfer-Encoding", "MIME-Version")


@dataclass(frozen=True)
class Reply:
    """What a METHOD:REPLY says: who (``attendee``, an address in lower case) answered what
    (``partstat``, e.g. DECLINED) to which version (``sequence``) of which entry (``uid``)."""

    uid: str
    sequence: int
    attendee: str
    partstat: str


def _property(line: str) -> tuple[str, dict[str, str], str] | None:
    """One content line: ``NAME;PARAM=value;PARAM="quoted: value":value``. None without a value."""
    segments, start, quoted = [], 0, False
    for i, c in enumerate(line):
        if c == '"':
            quoted = not quoted
        elif not quoted and c in ";:":
            segments.append(line[start:i])
            start = i + 1
            if c == ":":
                break
    else:
        return None
    name, *params = segments
    found = {}
    for param in params:
        key, _, value = param.partition("=")
        found[key.strip().upper()] = value.strip().strip('"')
    return name.strip().upper(), found, line[start:].strip()


def parse_reply(ics: str) -> Reply | None:
    """The reply in an iCalendar text, or None if it is none: METHOD:REPLY, exactly one VEVENT
    with a UID and exactly one ATTENDEE (RFC 5546, 3.2.3). Components inside the VEVENT (an
    alarm) are skipped; a missing SEQUENCE is 0."""
    method, uid, sequence = None, None, "0"
    attendees: list[tuple[str, str]] = []
    events, depth, in_event = 0, 0, False
    for line in re.sub(r"\r?\n[ \t]", "", ics).splitlines():  # unfold (RFC 5545, 3.1)
        found = _property(line)
        if found is None:
            continue
        name, params, value = found
        if name in ("BEGIN", "END"):
            component = value.upper()
            if in_event:
                if name == "BEGIN":
                    depth += 1
                elif depth:
                    depth -= 1
                elif component == "VEVENT":
                    in_event = False
            elif name == "BEGIN" and component == "VEVENT":
                in_event, events = True, events + 1
        elif not in_event:
            if name == "METHOD":
                method = value.upper()
        elif depth:
            continue
        elif name == "UID":
            uid = value
        elif name == "SEQUENCE":
            sequence = value
        elif name == "ATTENDEE":
            attendees.append((value, params.get("PARTSTAT", "NEEDS-ACTION").upper()))
    if method != "REPLY" or events != 1 or not uid or len(attendees) != 1:
        return None
    if not SEQUENCE.fullmatch(sequence):
        return None
    address, partstat = attendees[0]
    if address[:7].lower() != "mailto:" or "@" not in address:
        return None
    return Reply(uid, int(sequence), address[7:].strip().lower(), partstat)


def raw_message(body: bytes) -> bytes | None:
    """The mail itself from the webhook's JSON (``raw``, a string of the whole message), with CRLF
    as its only line end: dkimpy ends a line only at LF, Python's email parser also at a bare CR
    (review of #67)."""
    try:
        data = json.loads(body)
    except (ValueError, RecursionError):
        return None
    raw = data.get("raw") if isinstance(data, dict) else None
    if not isinstance(raw, str) or not raw:
        return None
    return LINE_END.sub(b"\r\n", raw.encode("utf-8", "replace"))


def read(raw: bytes) -> tuple[dkim.DKIM, Message] | None:
    """The mail as dkimpy splits it into headers and body, and as Python's email parser reads the
    same headers and body: what the checks read is what the signature covers (review of #67).
    None if dkimpy cannot split it."""
    try:
        verifier = dkim.DKIM(raw, timeout=DNS_SECONDS)
    except (dkim.DKIMException, IndexError):  # IndexError: the first line continues a header
        return None
    head = b"".join(name + b":" + value for name, value in verifier.headers)
    return verifier, message_from_bytes(head + b"\r\n" + verifier.body, policy=policy.default)


def calendar_texts(message: Message) -> list[str]:
    """The iCalendar parts of the mail, as text: Outlook sends ``text/calendar`` as an
    alternative, Gmail adds the same as an ``application/ics`` attachment."""
    texts = []
    for part in message.walk():
        if part.is_multipart() or part.get_content_type() not in (
            "text/calendar",
            "application/ics",
        ):
            continue
        payload = part.get_payload(decode=True) or b""
        if len(payload) > MAX_ICS:
            continue
        try:
            texts.append(payload.decode(part.get_content_charset() or "utf-8", "replace"))
        except LookupError:  # an unknown charset
            texts.append(payload.decode("utf-8", "replace"))
        if len(texts) == MAX_PARTS:
            break
    return texts


def sender(message: Message) -> str | None:
    """The one address in the one From header, in lower case."""
    values = message.get_all("From") or []
    if len(values) != 1:
        return None
    pairs = getaddresses([str(values[0])])
    if len(pairs) != 1 or "@" not in pairs[0][1]:
        return None
    return pairs[0][1].strip().lower()


def dns_txt(name: bytes, timeout: int = DNS_SECONDS) -> bytes | None:
    """The DKIM key's TXT record (dnspython); the tests put their own key here."""
    return get_txt(name, timeout=timeout)


def doubled(message: Message) -> bool:
    """A header of ``ONCE`` comes more than once."""
    return any(len(message.get_all(name) or []) > 1 for name in ONCE)


def signed_by(verifier: dkim.DKIM, address: str) -> bool:
    """A valid DKIM signature of the domain of ``address`` or of a parent domain (relaxed
    alignment as in DMARC, without the public suffix list: no key can be published for a domain
    one does not own), which signs From and the whole body. Signatures of other domains are not
    looked up at all, so nobody can make the app query a domain of their choosing.
    ``verifier``: the mail as ``read`` split it."""
    domain = address.rpartition("@")[2].rstrip(".").lower()
    signatures = [value for name, value in verifier.headers if name.lower() == b"dkim-signature"]
    tried = 0
    for index, value in enumerate(signatures):
        try:
            tags = parse_tag_value(value)
        except InvalidTagValueList:  # not a DKIMException
            continue
        signer = tags.get(b"d", b"").decode("ascii", "replace").rstrip(".").lower()
        signed = {h.strip().lower() for h in tags.get(b"h", b"").split(b":")}
        if b"l" in tags or b"from" not in signed or "." not in signer:
            continue
        if domain != signer and not domain.endswith("." + signer):
            continue
        if tried == MAX_SIGNATURES:
            break
        tried += 1
        try:
            if verifier.verify(idx=index, dnsfunc=dns_txt):
                return True
        except dkim.DKIMException:
            continue
    return False


def handle(db: Session, mailer: EmailSender, body: bytes, now: datetime) -> str:
    """One call of the webhook. What became of it, for the log and the tests: "declined" (marked
    and told), "declined, no mail" (marked, the mail was over its limits or failed) or why it was
    dropped. Nothing of the reply in it (NFR-5)."""
    raw = raw_message(body)
    mail = None if raw is None else read(raw)
    if mail is None:
        return "no message"
    verifier, message = mail
    replies = [r for r in map(parse_reply, calendar_texts(message)) if r is not None]
    if not replies:
        return "no reply"
    reply = replies[0]
    match = UID.fullmatch(reply.uid)
    if match is None or calendar.uid(int(match[1])) != reply.uid:
        return "not a booking"
    booking_id = int(match[1])
    row = db.execute(
        select(Booking, Slot).join(Slot, Slot.id == Booking.slot_id).where(Booking.id == booking_id)
    ).first()
    if row is None or row.Booking.status != BookingStatus.ACTIVE or row.Slot.start <= now:
        return "no active session"
    booking, slot = row.Booking, row.Slot
    student = next(
        (
            s
            for s in (slot.owner_id, booking.booker_id)
            if (calendar.email_of(db, s) or "").lower() == reply.attendee
        ),
        None,
    )
    if student is None or not calendar.has_entry(booking, student):
        return "not an invited student"
    if reply.sequence > booking.calendar_sequence:
        return "unknown version"
    if reply.partstat != "DECLINED":
        return "not declined"
    if calendar.declined(booking, student):
        return "declined before"
    if doubled(message):
        return "header twice"
    if sender(message) != reply.attendee:
        return "other sender"
    release(db)  # no connection held during the DNS lookup (db.release)
    if not signed_by(verifier, reply.attendee):
        return "not signed"
    booking = calendar.locked_booking(db, booking_id)
    if (
        booking is None
        or booking.status != BookingStatus.ACTIVE
        or not calendar.has_entry(booking, student)
        or calendar.declined(booking, student)
    ):
        db.rollback()  # cancelled, removed or told in the meantime
        return "changed meanwhile"
    calendar.set_declined(booking, student, True)
    db.commit()
    return "declined" if _tell(db, mailer, booking, slot, student, now) else "declined, no mail"


def _tell(
    db: Session, mailer: EmailSender, booking: Booking, slot: Slot, student: int, now: datetime
) -> bool:
    """The mail «still takes place», within its limits: of all (rate_limit.decline_mails_total)
    and of each student (decline_mails_by_student; review of #67: declining, sending the entry
    again and declining once more, or the old reply again, would use up the mails of all). Not
    sent again: the session page shows the decline all the same."""
    to = calendar.email_of(db, student)
    item = calendar.entry(db, booking, slot, student)
    mail = entry_declined_mail(
        to,
        item.partner,
        slot.start,
        calendar.session_link(booking.id),
        free_until=rules.free_cancel_until(slot.start),
        now=now,
    )
    release(db)  # nothing held while it is counted and sent (db.release)
    if not rate_limit.try_hit_all(
        (rate_limit.mails_total, "all"),
        (rate_limit.session_mails_total, "all"),
        (rate_limit.student_session_mails_total, "all"),
        (rate_limit.session_mails_by_sender, str(student)),
        (rate_limit.decline_mails_by_student, str(student)),
        (rate_limit.decline_mails_total, "all"),
    ):
        log.warning("Mail limit reached; no mail about the decline of booking %s", booking.id)
        return False
    try:
        mailer.send(mail)
    except Exception:
        log.exception("Sending the mail about the decline of booking %s failed", booking.id)
        return False
    return True

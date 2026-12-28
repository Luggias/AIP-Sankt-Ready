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
student only if all of this holds, in this order:

- the mail has a ``text/calendar`` part of its own (not in an attachment or a forwarded mail) with
  METHOD:REPLY, one VEVENT and one ATTENDEE, and its UID has the form of a booking of this app
  (``calendar.uid``);
- the ATTENDEE is an address of HSG students (replies from other universities are dropped until
  their signatures are checked too, #120), it declined, the From header is that
  same address, and no header that says how to read the body comes twice;
- the raw mail carries a valid DKIM signature of ``student.unisg.ch`` or of ``unisg.ch`` (HSG's
  Microsoft 365 signs as the domain of the address), which covers From, Content-Type, MIME-Version
  and the whole body (no ``l=``). Its key is looked up in DNS only now;
- then, under the lock of the booking: it is active and not started, the ATTENDEE is one of its two
  students and got the entry by mail, the SEQUENCE is not higher than the last version sent, and
  the decline is not marked yet.

Reviews of #67 by Luggias: the checks read the very headers and body that dkimpy verifies (``read``;
Python's email parser also ended a line at a bare CR, dkimpy only at LF). Python parses only a
bounded number of short headers and MIME parts (``_Bounded``; its parser takes quadratic time on
many ``;``), and dkimpy checks only short signatures of a mail with a bounded number of headers and
lines of headers (``MAX_SIGNATURE``, ``MAX_HEADERS``, ``MAX_HEADER_LINES``; it takes quadratic time
on long ones). The signature is checked before the database is asked, so whether the DNS is asked
tells nothing about who has a session with whom; and it is always HSG's domain, never one of the
caller's choosing.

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
from email import message_from_bytes
from email.message import EmailMessage, Message
from email.policy import EmailPolicy

import dkim
from dkim.dnsplug import get_txt
from dkim.util import InvalidTagValueList, parse_tag_value
from sqlalchemy.orm import Session

from app.db import release
from app.models import Booking, BookingStatus, Slot
from app.services import calendar, rate_limit, rules
from app.services.email import EmailSender, entry_declined_mail

log = logging.getLogger(__name__)

HSG_DOMAIN = "@student.unisg.ch"  # the only one whose replies count so far (#120)

# Bytes of one webhook call. Forward Email's JSON holds the mail more than once (raw, headers,
# headerLines, text, html); a reply from Microsoft 365 is some 20 KB, most of it headers, so its
# X-MS headers come about three times. 256 KB leaves room for a comment and a logo (review of #67:
# 1 MB, then 128 KB; third round: 256 KB once nothing grows faster than the mail).
MAX_BODY = 256_000
# Characters of one header that Python parses (PARSED). Fourth review of #67: with 1000, 29 From
# full of ',' took 0.64 s; the longest of a real reply, Exchange's Content-Type, has 95.
MAX_HEADER = 300
MAX_PARSED = 30  # such headers in one mail, in all its MIME parts; a reply has about 15
# Third review of #67 by Luggias: dkimpy takes quadratic time on a long h= (re.split), on many
# names in h= against many headers (select_headers) and on a b tag with many folded lines
# (RE_BTAG), all forged before any key is checked. These bound each: a signature of Microsoft 365
# is some 600 bytes with 7 names, a reply has some 60 headers and 3 MIME parts.
MAX_HEADERS = 200  # headers of the mail itself (dkimpy's split)
# Lines of headers, folded ones included. Fourth review of #67: dkimpy joins the folded lines of a
# header one by one (rfc822_parse, +=), in quadratic time, before any bound above (84 000 folds took
# 0.35 s). A reply from Microsoft 365 has some 150, its X-MS headers folded.
MAX_HEADER_LINES = 2_000
MAX_SIGNATURE = 1_500  # bytes of a DKIM-Signature that is checked; a longer one is skipped
MAX_SIGNED_NAMES = 30  # names in its h=; more: skipped
MAX_MIME_PARTS = 100  # MIME parts Python builds of one mail (a reply has 3, with a logo a few more)
# The longest run of spaces and tabs in the body. dkimpy's relaxed canonicalization of the body
# takes quadratic time on a long one (100 000 spaces took 9 s), also with a wrong bh=, once the key
# of selector1 is found (found while fixing the third review of #67). Quoted-printable and base64,
# as Microsoft 365 sends a reply, have lines of at most 76 characters.
MAX_BLANKS = 200
MAX_PARTS = 5  # iCalendar parts of one mail that are read (Outlook sends one)
MAX_ICS = 64_000  # bytes of one iCalendar part
MAX_SIGNATURES = 3  # aligned DKIM signatures that are checked, each with a DNS lookup
DNS_SECONDS = 5

UID = re.compile(r"booking-([0-9]{1,9})@[^\s@]+")
SEQUENCE = re.compile(r"[0-9]{1,9}")
LINE_END = re.compile(rb"\r\n|\r|\n")
HEAD_END = re.compile(rb"\n\r?\n")  # the empty line after the headers, as dkimpy splits lines
BLANKS = re.compile(rb"[\t ]+")  # linear: a run ends where the next byte is no blank
# Python reads the first of two, dkimpy verifies the last (from the bottom, RFC 6376, 5.4.2): one
# put in front could make a signed body read as something else.
ONCE = ("From", "Content-Type", "Content-Transfer-Encoding", "MIME-Version")
# The headers that Python's parser reads: the reading below and its own (Content-Type, to find the
# MIME parts). Only these are bounded; others, like Microsoft's long X-MS headers, stay unparsed.
PARSED = frozenset(name.lower() for name in (*ONCE, "Content-Disposition"))
# In h= of the signature: who sent it and how to read the body. A Content-Type that is not signed
# could be replaced (review of #67); DKIM signs a missing header as empty, so none can be added.
SIGNED = frozenset({b"from", b"content-type", b"mime-version"})


@dataclass(frozen=True)
class Reply:
    """What a METHOD:REPLY says: who (``attendee``, an address in lower case) answered what
    (``partstat``, e.g. DECLINED) to which version (``sequence``) of which entry (``uid``)."""

    uid: str
    sequence: int
    attendee: str
    partstat: str


@dataclass(frozen=True)
class Mail:
    """What the checks need of one mail (``read``): the signatures (``verifier``), its iCalendar
    parts as text, its sender and whether a header of ``ONCE`` comes twice."""

    verifier: dkim.DKIM
    calendars: list[str]
    sender: str | None
    doubled: bool


class _TooMuch(ValueError):
    """A header of ``PARSED`` is too long, or there are too many (``_Bounded``)."""


class _TooManyParts(ValueError):
    """More than MAX_MIME_PARTS MIME parts (``_Bounded``)."""


def _part(policy: "_Bounded") -> EmailMessage:
    """Each MIME part Python builds, counted before it is built (third review of #67: 12 500 empty
    parts took 1.8 s)."""
    policy.parts[0] -= 1
    if policy.parts[0] < 0:
        raise _TooManyParts()
    return EmailMessage(policy=policy)


class _Bounded(EmailPolicy):
    """policy.default, but the reading stops at a header of ``PARSED`` longer than MAX_HEADER, or at
    more than MAX_PARSED of them, in any MIME part, before Python parses it (review of #67 by
    Luggias): its parser takes quadratic time on a Content-Type with many ``;`` (20 000 took 5 s),
    also folded into short lines. It also stops at more than MAX_MIME_PARTS parts. One instance per
    mail: ``left`` and ``parts`` count down."""

    left: list[int] | None = None
    parts: list[int] | None = None
    message_factory = staticmethod(_part)  # the parser calls it with policy=self

    def header_source_parse(self, sourcelines: list[str]) -> tuple[str, str]:
        name, value = super().header_source_parse(sourcelines)
        if name.lower() in PARSED:
            self.left[0] -= 1
            if len(value) > MAX_HEADER or self.left[0] < 0:
                raise _TooMuch(name)
        return name, value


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


def message_of(verifier: dkim.DKIM) -> Message:
    """Python's reading of the headers and body that dkimpy split: what the checks read is what the
    signature covers (review of #67). Bounded (``_Bounded``)."""
    head = b"".join(name + b":" + value for name, value in verifier.headers)
    bounded = _Bounded(left=[MAX_PARSED], parts=[MAX_MIME_PARTS])
    return message_from_bytes(head + b"\r\n" + verifier.body, policy=bounded)


def header_lines(raw: bytes) -> int:
    """Lines up to the first empty one, folded ones included, counted in linear time."""
    end = HEAD_END.search(raw)
    return raw.count(b"\n", 0, end.start() if end else len(raw)) + 1


def read(raw: bytes) -> Mail | str:
    """All that the checks read of the mail, in one place; or why it cannot be read."""
    if header_lines(raw) > MAX_HEADER_LINES:  # before dkimpy joins them (fourth review of #67)
        return "headers too long or too many"
    try:
        verifier = dkim.DKIM(raw, timeout=DNS_SECONDS)
    except (dkim.DKIMException, IndexError):  # IndexError: the first line continues a header
        return "no message"
    if len(verifier.headers) > MAX_HEADERS:  # select_headers in dkimpy (third review of #67)
        return "headers too long or too many"
    if max(map(len, BLANKS.findall(verifier.body)), default=0) > MAX_BLANKS:
        return "blanks too long"
    try:
        message = message_of(verifier)
        return Mail(verifier, calendar_texts(message), sender(message), doubled(message))
    except _TooMuch:
        return "headers too long or too many"
    except _TooManyParts:
        return "too many MIME parts"
    except RecursionError:  # Python's parser on deeply nested comments in a header
        return "headers too deep"


def calendar_texts(message: Message) -> list[str]:
    """The iCalendar parts of the mail, as text: ``text/calendar`` in the mail itself, as Outlook
    sends it (an alternative of the text). Not in an attachment and not in a mail inside it
    (``message/*``, a forwarded one; review of #67): forwarding a prepared mail must not decline.
    Each part's Content-Type is parsed once (Python parses a header anew at every get; third review
    of #67), and the parts wait on a stack, not at the front of a list."""
    texts: list[str] = []
    parts = [message]
    while parts and len(texts) < MAX_PARTS:
        part = parts.pop()
        kind = part.get_content_type()
        if kind.startswith("message/") or part.get_content_disposition() == "attachment":
            continue
        if part.is_multipart():
            parts.extend(reversed(part.get_payload()))  # the first is read next: the mail's order
            continue
        if kind != "text/calendar":
            continue
        payload = part.get_payload(decode=True) or b""
        if len(payload) > MAX_ICS:
            continue
        try:
            texts.append(payload.decode(part.get_content_charset() or "utf-8", "replace"))
        except (LookupError, UnicodeError):  # an unknown charset, or one like idna that fails
            texts.append(payload.decode("utf-8", "replace"))
    return texts


def sender(message: Message) -> str | None:
    """The one address in the one From header, in lower case, as Python's parser reads it and
    without defects. Not the decoded text read again (review of #67): an encoded word that spells
    an address is no address."""
    if count(message, "From") != 1:
        return None
    header = message["From"]
    addresses = getattr(header, "addresses", ())
    if header.defects or len(addresses) != 1 or "@" not in addresses[0].addr_spec:
        return None
    return addresses[0].addr_spec.lower()


def dns_txt(name: bytes, timeout: int = DNS_SECONDS) -> bytes | None:
    """The DKIM key's TXT record (dnspython); the tests put their own key here."""
    return get_txt(name, timeout=timeout)


def count(message: Message, name: str) -> int:
    """How often the header comes, without parsing it: Python parses a header anew at every get,
    and 29 From full of 'a,' took 0.26 s even with 300 characters (fourth review of #67)."""
    return sum(1 for found, _ in message.raw_items() if found.lower() == name.lower())


def doubled(message: Message) -> bool:
    """A header of ``ONCE`` comes more than once."""
    return any(count(message, name) > 1 for name in ONCE)


def signed_by(verifier: dkim.DKIM, address: str) -> bool:
    """A valid DKIM signature of the domain of ``address`` or of a parent domain (relaxed
    alignment as in DMARC, without the public suffix list: no key can be published for a domain
    one does not own), which signs the headers of ``SIGNED`` and the whole body. Signatures of
    other domains are not looked up at all, so nobody can make the app query a domain of their
    choosing. A signature longer than MAX_SIGNATURE or with more than MAX_SIGNED_NAMES names in h=
    is skipped before anything parses it (third review of #67: dkimpy takes quadratic time on it).
    ``verifier``: the mail as ``read`` split it."""
    domain = address.rpartition("@")[2].rstrip(".").lower()
    signatures = [value for name, value in verifier.headers if name.lower() == b"dkim-signature"]
    tried = 0
    for index, value in enumerate(signatures):
        if len(value) > MAX_SIGNATURE:
            continue
        try:
            tags = parse_tag_value(value)
        except InvalidTagValueList:  # not a DKIMException
            continue
        signer = tags.get(b"d", b"").decode("ascii", "replace").rstrip(".").lower()
        names = tags.get(b"h", b"").split(b":")
        signed = {h.strip().lower() for h in names}
        if len(names) > MAX_SIGNED_NAMES:
            continue
        if b"l" in tags or not signed >= SIGNED or "." not in signer:
            continue
        if domain != signer and not domain.endswith("." + signer):
            continue
        if tried == MAX_SIGNATURES:
            break
        tried += 1
        try:
            if verifier.verify(idx=index, dnsfunc=dns_txt):
                return True
        except Exception:  # dkimpy's errors and others, such as dnspython's LabelTooLong for a
            continue  # selector over 63 characters: this one does not count (third review of #67)
    return False


def handle(db: Session, mailer: EmailSender, body: bytes, now: datetime) -> str:
    """One call of the webhook. What became of it, for the log and the tests: "declined" (marked
    and told), "declined, no mail" (marked, the mail was over its limits or failed) or why it was
    dropped. Nothing of the reply in it (NFR-5)."""
    raw = raw_message(body)
    if raw is None:
        return "no message"
    mail = read(raw)
    if isinstance(mail, str):
        return mail
    replies = [r for r in map(parse_reply, mail.calendars) if r is not None]
    if not replies:
        return "no reply"
    reply = replies[0]
    match = UID.fullmatch(reply.uid)
    if match is None or calendar.uid(int(match[1])) != reply.uid:
        return "not a booking"
    if not reply.attendee.endswith(HSG_DOMAIN):
        return "not an HSG address"
    if reply.partstat != "DECLINED":
        return "not declined"
    if mail.doubled:
        return "header twice"
    if mail.sender != reply.attendee:
        return "other sender"
    # Before the database (review of #67): whether the DNS is asked must not tell who has a session
    # with whom. Nothing is held during the lookup (db.release).
    release(db)
    if not signed_by(mail.verifier, reply.attendee):
        return "not signed"
    booking = calendar.locked_booking(db, int(match[1]))
    slot = None if booking is None else db.get(Slot, booking.slot_id)
    outcome = _invited(db, booking, slot, reply, now)
    if isinstance(outcome, str):
        db.rollback()
        return outcome
    calendar.set_declined(booking, outcome, True)
    db.commit()
    return "declined" if _tell(db, mailer, booking, slot, outcome, now) else "declined, no mail"


def _invited(
    db: Session, booking: Booking | None, slot: Slot | None, reply: Reply, now: datetime
) -> int | str:
    """The student whose decline this is, or why it is none; under the lock of the booking, once
    the signature is valid."""
    if booking is None or booking.status != BookingStatus.ACTIVE or slot.start <= now:
        return "no active session"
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
    if calendar.declined(booking, student):
        return "declined before"
    return student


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

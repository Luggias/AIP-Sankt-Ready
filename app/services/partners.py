"""«Partners» (#91, CS 1): who had a session with whom, and what the two may write to each other.

- A **partner** is someone with whom at least one session took place: not cancelled, over (its
  planned end has passed, or one of the two ended it, #54), and without a no-show report of
  either (FR-26). A report that comes in later, up to 7 days after, ends it again, for both,
  unless they had another session.
  [assumption] The rule of the issue, kept by CS 1 (28.12.2026), for the group to confirm: a
  session also counts without an agreed setup, or if one of the two ended it right after the
  start. Then a no-show can mostly not be reported, so someone who never came is a partner
  (docs/threat-model.md, section 6).
- **Messages** are plain text of at most MAX_LENGTH characters, cleaned like every text of a
  student in our mails (``visible_text``; ``_clean_line`` has the differences); links are never
  made clickable. At most PER_DAY per student in 24 hours, to all partners together; counted from
  the messages themselves, so the limit survives a restart, and messages that went with the
  account of a recipient do not count any more.
- A **suspended** student (FR-29) reads but does not write (decision CS 1, 28.12.2026). The
  partner can still write and is not told.
- They stay until one of the two **deletes the account** (#52): then the messages of both go, and
  the partner keeps the list of sessions with «Deleted account».
- No mails, and the sender does not learn whether a message was read.
- Blocking and reporting a person come with #95 (decision CS 1; docs/threat-model.md, section 6).
"""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.orm import Session

from app.models import Booking, BookingStatus, PartnerMessage, Rating, Slot
from app.services.email import visible_text

MAX_LENGTH = 1000
PER_DAY = 100
DAY = timedelta(hours=24)
PAGE = 50  # messages the page loads at once

EMPTY = "Write a message first."
TOO_LONG = f"A message may have at most {MAX_LENGTH:,} characters."
TOO_MANY = f"You can send at most {PER_DAY} messages a day. Try again tomorrow."
SUSPENDED = "You are suspended and cannot write messages."
DELETED = "This account was deleted."

# U+200D (zero width joiner) between two emoji makes them one («woman» + «laptop»). It is
# invisible, so visible_text drops it; here it stays, but only there. Without U+2800-28FF
# (Braille), whose blank pattern visible_text drops.
_EMOJI = "\u2190-\u27ff\u2900-\u2bff\U0001f000-\U0001faff"
_JOINER = "\u200d"
_JOINED = re.compile(f"(?<=[{_EMOJI}\ufe0f]){_JOINER}(?=[{_EMOJI}])")
# Code points that Unicode reserves for invisible characters, not assigned yet
# (Default_Ignorable_Code_Point), so without a category that tells.
_RESERVED = re.compile("[\u2065\ufff0-\ufff8\U000e0000-\U000e0fff]")


@dataclass(frozen=True)
class PastSession:
    booking: Booking
    slot: Slot
    partner_id: int

    @property
    def ended_at(self) -> datetime:
        return self.booking.ended_at or _planned_end(self.slot)


def _planned_end(slot: Slot) -> datetime:
    return slot.start + timedelta(minutes=slot.duration_minutes)


def sessions(db: Session, user_id: int, now: datetime) -> list[PastSession]:
    """The sessions of a student that took place, oldest first."""
    no_show = exists().where(Rating.booking_id == Booking.id, Rating.no_show)
    rows = db.execute(
        select(Booking, Slot)
        .join(Slot, Slot.id == Booking.slot_id)
        .where(
            Booking.status == BookingStatus.ACTIVE,
            or_(Booking.booker_id == user_id, Slot.owner_id == user_id),
            Slot.start <= now,
            ~no_show,
        )
        .order_by(Slot.start, Booking.id)
    ).all()
    return [
        PastSession(b, s, s.owner_id if b.booker_id == user_id else b.booker_id)
        for b, s in rows
        if b.ended_at is not None or _planned_end(s) <= now
    ]


def between(user_id: int, partner_id: int):
    """SQL: the messages of the two, in both directions."""
    return or_(
        and_(PartnerMessage.sender_id == user_id, PartnerMessage.recipient_id == partner_id),
        and_(PartnerMessage.sender_id == partner_id, PartnerMessage.recipient_id == user_id),
    )


def unread(db: Session, user_id: int, partner_ids: Iterable[int]) -> dict[int, int]:
    """Unread messages per partner; partners without any are left out."""
    rows = db.execute(
        select(PartnerMessage.sender_id, func.count())
        .where(
            PartnerMessage.recipient_id == user_id,
            PartnerMessage.read_at.is_(None),
            PartnerMessage.sender_id.in_(set(partner_ids)),
        )
        .group_by(PartnerMessage.sender_id)
    )
    return {sender_id: n for sender_id, n in rows}


def sent_today(db: Session, user_id: int, now: datetime) -> int:
    """Messages of the last 24 hours. Under the lock of the student (slots.lock_student), else
    requests at the same moment would all count the same number."""
    return db.scalar(
        select(func.count())
        .select_from(PartnerMessage)
        .where(PartnerMessage.sender_id == user_id, PartnerMessage.created_at > now - DAY)
    )


def _clean_line(line: str) -> str:
    line = line.replace("\t", " ")  # visible_text drops it: "Mon\t10:00" from a table
    shown = _JOINER.join(visible_text(part) for part in _JOINED.split(line))
    # combining marks and variation selectors alone show nothing or a stray accent
    visible = any(unicodedata.category(c)[0] not in "MZ" for c in _RESERVED.sub("", shown))
    return shown if visible else ""


def _clean_once(text: str) -> str:
    lines: list[str] = []
    for line in unicodedata.normalize("NFC", text).splitlines():
        shown = _clean_line(line)
        if shown or (lines and lines[-1]):  # at most one empty line in a row, none at the top
            lines.append(shown)
    return "\n".join(lines).strip()


def clean(text: str) -> str:
    """The text as it is stored and shown: in NFC, no control, bidi or blank characters, at most
    one empty line in a row. Dropping a character can bring two together that NFC joins, and NFC
    can split one into several marks, so again until nothing changes (it only gets shorter in
    visible characters; three rounds were the most in the tests, ten are the stop)."""
    for _ in range(10):
        cleaned = _clean_once(text)
        if cleaned == text:
            break
        text = cleaned
    return text

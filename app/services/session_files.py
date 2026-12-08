"""PDFs for the preparation of a session (#55, CS 2): the rules, apart from the routes.

- Up to MAX_FILES per student and session, so one cannot take the other's places (review of
  PR #71 by CS 1; decision Lukas 8.12.2026), each at most MAX_BYTES; uploads from the booking
  until the session is over, also when one of the two ended it early (#54, decision Lukas).
- Per student UPLOADS_PER_DAY and at most BYTES_PER_STUDENT over all their sessions (review of
  PR #71: without it, a few accounts with sessions booked 90 days ahead fill TOTAL_BYTES), and
  all files together at most TOTAL_BYTES: the database has a fixed 32 GiB (docs/runbook.md).
- Deleted KEEP after the end of the session (the tick, as long as the window to rate), at once
  with a cancellation (``drop``), and with the booking or the account (CASCADE).
"""

import re
import unicodedata
from datetime import datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import Booking, BookingStatus, SessionFile, Slot
from domain.ratings_blacklist import RATING_WINDOW

MAX_FILES = 3  # per student and session
MAX_BYTES = 5 * 1024 * 1024
UPLOADS_PER_DAY = 20  # app/services/rate_limit.session_files_by_student
BYTES_PER_STUDENT = 50 * 1024 * 1024  # 10 full files (decision Lukas 8.12.2026)
TOTAL_BYTES = 2 * 1024**3
KEEP = RATING_WINDOW  # 7 days after the end
NAME_LENGTH = 100
PDF_MAGIC = b"%PDF-"


def clean_name(raw: str | None) -> str:
    """The name shown to the other student: no path, no control or format characters (e.g. a
    right-to-left mark that turns «cv‮fdp.exe» around), at most NAME_LENGTH characters, and
    always ending in .pdf. It never decides the type: the content is checked (``looks_like_pdf``)
    and the download is always sent as a PDF attachment."""
    name = re.split(r"[/\\]", raw or "")[-1]
    name = "".join(c for c in name if unicodedata.category(c)[0] != "C")
    name = " ".join(name.split()).strip(" .")
    stem = name[:-4] if name.lower().endswith(".pdf") else name
    stem = stem.strip(" .")[: NAME_LENGTH - 4].rstrip(" .")
    return f"{stem or 'file'}.pdf"


def looks_like_pdf(content: bytes) -> bool:
    """PDF readers accept the header within the first 1024 bytes (like the CV, app/api/cv.py)."""
    return PDF_MAGIC in content[:1024]


def session_end(booking: Booking, slot: Slot) -> datetime:
    """The end of the session: when one of the two ended it early (#54), or as planned."""
    return booking.ended_at or slot.start + timedelta(minutes=slot.duration_minutes)


def uploads_open(booking: Booking, slot: Slot, now: datetime) -> bool:
    return now < session_end(booking, slot)


def count(db: Session, booking_id: int, uploader_id: int) -> int:
    """The files this student added to this session."""
    return db.scalar(
        select(func.count())
        .select_from(SessionFile)
        .where(SessionFile.booking_id == booking_id, SessionFile.uploader_id == uploader_id)
    )


def bytes_of(db: Session, uploader_id: int) -> int:
    """All the files this student added, over all sessions."""
    return db.scalar(
        select(func.coalesce(func.sum(SessionFile.size), 0)).where(
            SessionFile.uploader_id == uploader_id
        )
    )


def total_bytes(db: Session) -> int:
    return db.scalar(select(func.coalesce(func.sum(SessionFile.size), 0)))


def drop(db: Session, booking_id: int) -> None:
    """A cancellation deletes the files at once, in its own transaction (the caller commits)."""
    db.execute(delete(SessionFile).where(SessionFile.booking_id == booking_id))


def delete_old(db: Session, now: datetime) -> dict[str, int]:
    """Tick job: the files of sessions that ended more than KEEP ago, and those of cancelled
    bookings that a cancellation left (none should; a safety net). The end is computed in Python:
    a session moved or ended early has another one, and there are few files at any time."""
    rows = db.execute(
        select(SessionFile.id, Booking.status, Booking.ended_at, Slot.start, Slot.duration_minutes)
        .join(Booking, Booking.id == SessionFile.booking_id)
        .join(Slot, Slot.id == Booking.slot_id)
    ).all()
    old = [
        row.id
        for row in rows
        if row.status != BookingStatus.ACTIVE
        or (row.ended_at or row.start + timedelta(minutes=row.duration_minutes)) + KEEP <= now
    ]
    if old:
        db.execute(delete(SessionFile).where(SessionFile.id.in_(old)))
    db.commit()
    return {"session_files": len(old)}

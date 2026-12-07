"""Calendar entries for sessions: invitations by mail (FR-36, FR-37) and the own feed (CS 1).

Why no direct access to the students' calendars (calendar spike, docs/plan-cs1.md): in the HSG
tenant students may grant third-party apps only email and sign-in rights, so writing to Outlook
needs HSG IT. Instead:

- **Invitations by mail** (iMIP, RFC 6047): booking -> REQUEST, setup change -> REQUEST with a
  higher SEQUENCE, cancellation -> CANCEL. Every entry of a booking has the same UID, so Outlook,
  Gmail and Apple Mail update or remove the entry they already have.
- **Own feed** (METHOD:PUBLISH): all sessions of a student as one calendar to subscribe to.

Both are built here with `icalendar`. Times are UTC (domain/types.py); calendars show them in the
reader's zone.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from icalendar import Alarm, Calendar, Event, vCalAddress, vText
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Booking, BookingSetup, BookingStatus, CalendarSettings, Profile, Slot, User
from app.schemas import looks_like_link
from app.services.email import NO_ANSWER, CalendarPart, quoted, visible_name, visible_text
from domain.types import Format

FEED_PAST = timedelta(days=14)
# Idea of CS 2 (review of PR #14): a reminder in the entry itself, free through the calendar, no
# extra mail. Not every calendar takes the alarm of an invitation; some use their own default.
REMINDER_BEFORE = timedelta(minutes=30)

FORMAT_LABELS = {
    Format.CASE: "Case study",
    Format.TECHNICAL: "Technical",
    Format.FIT: "Personal fit",
}


@dataclass(frozen=True)
class SessionEntry:
    """What one student's calendar shows of one session."""

    booking_id: int
    start: datetime
    minutes: int
    format: Format
    partner: str
    online: bool
    location: str  # meeting link, place or the app's video call; "" while the setup has none
    focus: str
    preparation: str
    sequence: int  # goes up with every change, so calendars take the newer version


def base_url() -> str:
    return get_settings().app_base_url.rstrip("/")


def uid(booking_id: int) -> str:
    """The same for both students and for every version of the entry."""
    host = urlsplit(base_url()).hostname or "sanktready"
    return f"booking-{booking_id}@{host}"


def session_link(booking_id: int) -> str:
    return f"{base_url()}/sessions/{booking_id}"


def call_link(booking_id: int) -> str:
    """ADR-0006: the video call of the session in the app."""
    return f"{base_url()}/call.html?session={booking_id}"


def entry(db: Session, booking: Booking, slot: Slot, student_id: int) -> SessionEntry:
    """The session as ``student_id`` sees it: the other student is the partner."""
    partner_id = slot.owner_id if booking.booker_id == student_id else booking.booker_id
    partner = db.get(Profile, partner_id)
    setup = db.get(BookingSetup, booking.id)
    location = setup.location if setup else ""
    if setup is not None and setup.video_call:  # ADR-0006: the call page is the meeting link
        location = call_link(booking.id)
    return SessionEntry(
        booking_id=booking.id,
        start=slot.start,
        minutes=slot.duration_minutes,
        format=slot.format,
        # only visible characters, also in the invitation and the feed (package H, #32)
        partner=visible_name(partner.name) if partner else "your partner",
        online=setup.online if setup else slot.online,
        location=location,
        focus=setup.focus if setup else "",
        preparation=setup.preparation if setup else "",
        sequence=booking.calendar_sequence,
    )


def email_of(db: Session, student_id: int) -> str:
    return db.scalar(select(User.email).where(User.id == student_id))


def settings_of(db: Session, student_id: int) -> CalendarSettings | None:
    return db.get(CalendarSettings, student_id)


def wants_invitations(db: Session, student_id: int) -> bool:
    """FR-36: invitations by mail, unless the student subscribed to the own feed and turned them
    off (otherwise every session would be in their calendar twice)."""
    settings = settings_of(db, student_id)
    return settings is None or settings.invitations or settings.feed_token_hash is None


def has_entry(booking: Booking, student_id: int) -> bool:
    """FR-37: an invitation of this booking went to the student, so their calendar has the entry
    and a cancellation must remove it, whatever their setting is now."""
    return booking.booker_invited if student_id == booking.booker_id else booking.owner_invited


def set_entry(booking: Booking, student_id: int, value: bool) -> None:
    """A new entry or its removal also takes back a decline (#66): the calendar gets the session
    again, or has nothing left to decline."""
    if student_id == booking.booker_id:
        booking.booker_invited = value
    else:
        booking.owner_invited = value
    set_declined(booking, student_id, False)


def declined(booking: Booking, student_id: int) -> bool:
    """#66: the student declined the invitation in their calendar (a signed reply,
    app/services/replies.py), and no entry went to them since."""
    return booking.booker_declined if student_id == booking.booker_id else booking.owner_declined


def set_declined(booking: Booking, student_id: int, value: bool) -> None:
    if student_id == booking.booker_id:
        booking.booker_declined = value
    else:
        booking.owner_declined = value


def take_back_declines(booking: Booking, students: list[int]) -> list[int]:
    """#66: the students who declined and now get the entry again with the next mail (a setup
    change, or "Add it to my calendar again"). Under the lock of the booking, before the mail goes
    out; ``restore_decline`` puts the mark back if it is not sent."""
    again = [s for s in students if declined(booking, s)]
    for student_id in again:
        set_declined(booking, student_id, False)
    return again


def restore_decline(db: Session, booking_id: int, student_id: int, sequence: int) -> None:
    """The mail of version ``sequence`` that was to bring the entry back was not sent: the calendar
    still has none. Only while no later version went out, which may have brought it (like
    ``release_entry``)."""
    booking = locked_booking(db, booking_id)
    if (
        booking is not None
        and booking.calendar_sequence == sequence
        and has_entry(booking, student_id)
    ):
        set_declined(booking, student_id, True)
    db.commit()


def claim_entries(db: Session, booking: Booking, students: tuple[int, ...]) -> list[int]:
    """FR-37: the students who get a new entry with the next mail (they want invitations and have
    none yet), marked before the mail goes out, while the booking is locked: a cancellation in
    the same moment then sends the removal (review of PR #14 by CS 2, fourth round). If the mail
    is not sent, ``release_entry`` may take the mark back."""
    claimed = [s for s in students if wants_invitations(db, s) and not has_entry(booking, s)]
    for student_id in claimed:
        set_entry(booking, student_id, True)
    return claimed


def locked_booking(db: Session, booking_id: int) -> Booking | None:
    """The booking, locked and read again (not from the session's cache)."""
    return db.scalar(
        select(Booking)
        .where(Booking.id == booking_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def release_entry(
    db: Session, booking_id: int, student_id: int, sequence: int, value: bool = False
) -> None:
    """The mail of version ``sequence`` was not sent, so the calendar has what it had before:
    ``value``. Without an entry (False) only while no later version went out: that mail may have
    brought the entry, and a removal too many does no harm, one too few leaves the session in the
    calendar for good (review of PR #14 by CS 2, fifth round). With an entry (True: a removal
    that was not sent) always."""
    booking = locked_booking(db, booking_id)
    if booking is not None and (value or booking.calendar_sequence == sequence):
        set_entry(booking, student_id, value)
    db.commit()


def upcoming(db: Session, student_id: int, now: datetime) -> list[tuple[Booking, Slot]]:
    """The student's active sessions that have not started yet, as booker or as owner."""
    rows = db.execute(
        select(Booking, Slot)
        .join(Slot, Slot.id == Booking.slot_id)
        .where(
            Booking.status == BookingStatus.ACTIVE,
            or_(Booking.booker_id == student_id, Slot.owner_id == student_id),
            Slot.start > now,
        )
        .order_by(Slot.start)
    ).all()
    return [(booking, slot) for booking, slot in rows]


def feed_entries(db: Session, student_id: int, now: datetime) -> list[SessionEntry]:
    """The own feed: active sessions from two weeks ago on, so recent ones stay visible."""
    rows = db.execute(
        select(Booking, Slot)
        .join(Slot, Slot.id == Booking.slot_id)
        .where(
            Booking.status == BookingStatus.ACTIVE,
            or_(Booking.booker_id == student_id, Slot.owner_id == student_id),
            Slot.start >= now - FEED_PAST,
        )
        .order_by(Slot.start)
    ).all()
    return [entry(db, booking, slot, student_id) for booking, slot in rows]


def _description(item: SessionEntry, answerable: bool) -> str:
    """Sankt Ready's own lines first, then what the students wrote, marked: each line behind "> "
    and only with visible characters, as in the reminder of FR-9 (email.quoted). Before, the setup
    page's link came last, and a preparation with "Setup on Sankt Ready: https://…" put a fake
    line of the app above it (#32, from the review of package H, part 2).

    ``answerable``: an invitation still in force, which the calendar offers to accept or decline.
    Declining there changes nothing in the app, so it says where to cancel (CS 2, 2.12.2026)."""
    where = "Meeting link" if item.online else "Place"
    lines = [f"Setup on Sankt Ready: {session_link(item.booking_id)}"]
    if answerable:
        lines.append(NO_ANSWER)
    lines.append(f"Format: {FORMAT_LABELS[item.format]}")
    own_call = item.location == call_link(item.booking_id)  # the app's video call (ADR-0006)
    if own_call or not item.location:
        lines.append(f"{where}: {item.location or 'not agreed yet'}")
    written = []
    if item.location and not own_call:
        written.append(f"{where}:\n{quoted(item.location, one_line=True)}")
    if item.focus:
        written.append(f"Focus:\n{quoted(item.focus, one_line=True)}")
    if item.preparation:
        written.append(f"Preparation:\n{quoted(item.preparation)}")
    if written:
        lines.append("\nAs written by you and your partner:")
        lines += written
    return "\n".join(lines)


def _event(item: SessionEntry, cancelled: bool, attendee: str | None) -> Event:
    event = Event()
    event.add("uid", uid(item.booking_id))
    event.add("sequence", item.sequence)
    event.add("dtstamp", datetime.now(UTC))  # RFC 5545: in UTC (review of PR #14)
    event.add("dtstart", item.start)
    event.add("dtend", item.start + timedelta(minutes=item.minutes))
    event.add("summary", f"Mock interview with {item.partner} ({FORMAT_LABELS[item.format]})")
    event.add("description", _description(item, answerable=bool(attendee) and not cancelled))
    # One line, only visible characters: the place is the students' own text (#32). In person no
    # link, which the calendar would make clickable as the place of the entry; the setup refuses
    # one since the review of PR #35 by CS 2, an older one stays in the description, quoted.
    place = visible_text(item.location)
    if not item.online and looks_like_link(place):
        place = "In person, see the description"
    event.add("location", place or ("Online" if item.online else "To be agreed"))
    event.add("url", session_link(item.booking_id))
    event.add("status", "CANCELLED" if cancelled else "CONFIRMED")
    event.add("transp", "OPAQUE")
    if not cancelled:
        alarm = Alarm()
        alarm.add("action", "DISPLAY")
        alarm.add("description", f"Mock interview with {item.partner} in 30 minutes")
        alarm.add("trigger", -REMINDER_BEFORE)
        event.add_component(alarm)
    if attendee:  # invitations name an organiser and the recipient; the feed does not
        organizer = vCalAddress(f"mailto:{get_settings().mail_from}")
        organizer.params["cn"] = vText("Sankt Ready")
        event.add("organizer", organizer)
        guest = vCalAddress(f"mailto:{attendee}")
        # A hint only: Outlook sends "Accepted" to noreply anyway, where nobody reads it (1.12.2026)
        guest.params["rsvp"] = vText("FALSE")
        guest.params["partstat"] = vText("ACCEPTED")
        event.add("attendee", guest)
    return event


def _calendar(method: str, events: list[Event], name: str | None = None) -> str:
    calendar = Calendar()
    calendar.add("prodid", "-//Sankt Ready//Mock interviews//EN")
    calendar.add("version", "2.0")
    calendar.add("method", method)
    if name:
        calendar.add("x-wr-calname", name)
    for event in events:
        calendar.add_component(event)
    return calendar.to_ical().decode()


def invitation(item: SessionEntry, to: str) -> CalendarPart:
    """FR-36, FR-37: a new or changed entry for ``to``."""
    return CalendarPart("REQUEST", _calendar("REQUEST", [_event(item, False, to)]))


def cancellation(item: SessionEntry, to: str) -> CalendarPart:
    """FR-37: removes the entry (same UID, higher SEQUENCE than the last invitation)."""
    return CalendarPart("CANCEL", _calendar("CANCEL", [_event(item, True, to)]))


def feed(items: list[SessionEntry]) -> str:
    """The own feed of one student: all their active sessions (METHOD:PUBLISH)."""
    return _calendar("PUBLISH", [_event(i, False, None) for i in items], "Sankt Ready")

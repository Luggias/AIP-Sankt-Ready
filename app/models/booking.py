"""Slots, bookings and the session setup. FR-4, FR-7, FR-10, FR-11, FR-12, NFR-3; proposals of a
new time or a cancellation, and ending a session early (#54)."""

import enum
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models._columns import Json, created_at, str_enum, tz_datetime, updated_at
from domain.types import Format, Track


class Slot(Base):
    """A published time slot. ``booked`` of domain.types.Slot is derived from bookings."""

    __tablename__ = "slots"
    __table_args__ = (CheckConstraint("duration_minutes > 0", name="duration_positive"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    # RESTRICT: a user or slot with history cannot be hard-deleted (ratings and points stay, NFR-4).
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    start: Mapped[datetime] = tz_datetime(index=True)
    duration_minutes: Mapped[int] = mapped_column(Integer)
    # Session 2: the format belongs to the slot; its duration is one of DURATIONS[format].
    format: Mapped[Format] = mapped_column(str_enum(Format, "slot_format"))
    # #49 (weekly of 2.12.2026): the track the session is for, one of the owner's profile, and
    # the languages it can be held in, some of the profile's. The search compares these, not the
    # profile. NULL and [] only for slots published before; the search treats them as before.
    track: Mapped[Track | None] = mapped_column(str_enum(Track, "slot_track"), nullable=True)
    languages: Mapped[list[str]] = mapped_column(Json, default=list, server_default="[]")
    online: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = created_at()
    deleted_at: Mapped[datetime | None] = tz_datetime(nullable=True)  # FR-4: soft delete


class BookingStatus(enum.Enum):
    ACTIVE = "active"
    CANCELLED = "cancelled"


class CancelReason(enum.Enum):
    BY_STUDENT = "by_student"  # FR-10: points via booking_rules.cancellation_points
    SETUP_TIMEOUT = "setup_timeout"  # FR-12: no points
    SUSPENSION = "suspension"  # FR-29: no points for the other student
    AGREED = "agreed"  # #54: both agreed to cancel, no points (booking_rules, agreed_by_both)


class Booking(Base):
    __tablename__ = "bookings"
    __table_args__ = (
        # NFR-3: at most one active booking per slot, enforced by the database itself,
        # so 20 simultaneous requests cannot create a double booking.
        Index(
            "uq_bookings_active_slot",
            "slot_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
            sqlite_where=text("status = 'active'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    slot_id: Mapped[int] = mapped_column(ForeignKey("slots.id", ondelete="RESTRICT"))
    booker_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    status: Mapped[BookingStatus] = mapped_column(
        str_enum(BookingStatus, "booking_status"), default=BookingStatus.ACTIVE
    )
    created_at: Mapped[datetime] = created_at()
    # #57 (BWL 2, after #54): when the last new time was accepted (session_changes._move); NULL
    # if the session never moved. FR-12 counts from the later of the two: moved to less than
    # 24 h before the new start, the setup has no deadline, like a booking made then.
    moved_at: Mapped[datetime | None] = tz_datetime(nullable=True)
    # FR-12: when both were reminded to agree on the setup (48 h before); sent once. Also set
    # when the booker's own limit held their reminder back: the deadline applies then too, the
    # student with the slot is reminded, and the pages show it to both (third and fourth review
    # of PR #35 by CS 2, jobs.setup_deadlines).
    setup_reminded_at: Mapped[datetime | None] = tz_datetime(nullable=True)
    # FR-36, FR-37: version of the calendar entry sent by mail; each change or cancellation
    # sends a higher number, so calendars replace the entry instead of adding a second one.
    calendar_sequence: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # FR-37: the student's calendar holds the entry of this booking from an invitation by mail.
    # A cancellation removes it from whoever has one, also after they turned invitations off
    # (review of PR #14 by CS 2, third round).
    owner_invited: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false")
    )
    booker_invited: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false")
    )
    # #66: the student declined the invitation in their calendar (a signed reply, app/services/
    # replies.py), so the entry is probably gone there. Only while they have one (``*_invited``,
    # which stays true: Gmail and Apple keep a declined entry, and a cancellation must remove it).
    # The next entry sent to them takes the mark back (calendar.set_entry, setup._tell_both).
    owner_declined: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false")
    )
    booker_declined: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false")
    )
    # FR-9: when both were reminded of the session (24 h before); sent once (package H).
    reminded_at: Mapped[datetime | None] = tz_datetime(nullable=True)
    cancelled_at: Mapped[datetime | None] = tz_datetime(nullable=True)
    cancelled_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    cancel_reason: Mapped[CancelReason | None] = mapped_column(
        str_enum(CancelReason, "cancel_reason"), nullable=True
    )
    # ADR-0006: the name of the Zoom session, random so nobody can guess it. Created with the
    # first token and kept, so both students always land in the same session.
    call_topic: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # #54: one of the two ended the session early, for both: no call token after it, and the
    # session counts as over on the pages. Calendar entries, the slot and FR-26 stay as planned.
    ended_at: Mapped[datetime | None] = tz_datetime(nullable=True)
    # and who of the two ended it, shown on the session page: helps if a no-show is disputed
    # (review of #61 by CS 2). Like cancelled_by.
    ended_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class BookingSetup(Base):
    """FR-11: what both students agree on. A change resets all agreements (FR-12)."""

    __tablename__ = "booking_setups"

    booking_id: Mapped[int] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), primary_key=True
    )
    focus: Mapped[str] = mapped_column(String(200), default="")
    online: Mapped[bool] = mapped_column(Boolean, default=True)
    location: Mapped[str] = mapped_column(String(500), default="")  # room or online link
    # ADR-0006: online in the app's own video call instead of a link (location stays empty).
    video_call: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    preparation: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = updated_at()


class SetupAgreement(Base):
    """FR-12: one row per student who accepted the current setup."""

    __tablename__ = "setup_agreements"

    booking_id: Mapped[int] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), primary_key=True
    )
    student_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    agreed_at: Mapped[datetime] = created_at()


class NoticeKind(enum.Enum):
    SETUP_CANCELLED = "setup_cancelled"  # FR-12, to both students
    PARTNER_SUSPENDED = "partner_suspended"  # FR-29, to the other student of the session
    SUSPENDED = "suspended"  # FR-29, to the suspended student: one mail with all their sessions


class PendingNotice(Base):
    """A mail of the tick about a session it cancelled, not sent yet (review of PR #35 by CS 2).
    Written in the same commit as the cancellation and deleted when the mail goes out, so a mail
    that does not fit the daily budget waits for a later tick instead of being lost, as long as
    the session has not started (jobs._send_notices)."""

    __tablename__ = "pending_notices"

    booking_id: Mapped[int] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), primary_key=True
    )
    student_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    kind: Mapped[NoticeKind] = mapped_column(str_enum(NoticeKind, "notice_kind"))
    created_at: Mapped[datetime] = created_at()


class ProposalKind(enum.Enum):
    TIME = "time"  # move the session to ``start``
    CANCEL = "cancel"  # cancel it without points once both agree


class SessionProposal(Base):
    """#54 (weekly of 2.12.2026): a new time or a cancellation one student proposed and the other
    has not answered yet. At most one per session: a new one, by either, replaces it. It expires
    at the start of the session, a new time also at its own start, whichever comes first
    (app/api/session_changes.py); declined or withdrawn, the row is deleted."""

    __tablename__ = "session_proposals"

    booking_id: Mapped[int] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), primary_key=True
    )
    proposer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[ProposalKind] = mapped_column(str_enum(ProposalKind, "proposal_kind"))
    start: Mapped[datetime | None] = tz_datetime(nullable=True)  # the new start, for TIME
    # Sent back when accepting, so nobody accepts a proposal that was replaced in the meantime.
    created_at: Mapped[datetime] = created_at()


class SetupProposal(Base):
    """A change to a frozen setup (A12, after #54): once both agreed and the session starts within
    the 24 h of FR-12's deadline, a change no longer replaces the agreed setup. It waits here until
    the partner accepts it; until then the agreed setup applies (app/api/setup.py). At most one per
    session, a new one by either replaces it; it lapses at the start. Declined or withdrawn, the row
    is deleted."""

    __tablename__ = "setup_proposals"

    booking_id: Mapped[int] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), primary_key=True
    )
    proposer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # The fields of BookingSetup, as proposed
    focus: Mapped[str] = mapped_column(String(200), default="")
    online: Mapped[bool] = mapped_column(Boolean, default=True)
    location: Mapped[str] = mapped_column(String(500), default="")
    video_call: Mapped[bool] = mapped_column(Boolean, default=False)
    preparation: Mapped[str] = mapped_column(Text, default="")
    # Sent back when accepting, so nobody accepts a proposal that was replaced in the meantime.
    created_at: Mapped[datetime] = created_at()


class CallJoin(Base):
    """A student's first token for the session's video call (A12): who got one up to 15 minutes
    after the start (FR-26's NO_SHOW_DELAY) cannot be reported as a no-show (app/api/ratings.py).
    The server cannot see whether the student stayed in the call; a token is the closest it gets."""

    __tablename__ = "call_joins"

    booking_id: Mapped[int] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), primary_key=True
    )
    student_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    joined_at: Mapped[datetime] = created_at()

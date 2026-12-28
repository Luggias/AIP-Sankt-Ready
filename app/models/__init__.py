"""All tables; importing this module registers them on Base.metadata (used by Alembic)."""

from app.models.account import (
    AuthSession,
    KeptPoints,
    PasswordResetToken,
    PendingRegistration,
    User,
)
from app.models.booking import (
    Booking,
    BookingSetup,
    BookingStatus,
    CallJoin,
    CancelReason,
    NoticeKind,
    PendingNotice,
    ProposalKind,
    SessionProposal,
    SetupAgreement,
    SetupProposal,
    Slot,
)
from app.models.calendar import AvailabilityWindow, BusyTime, CalendarSettings, CalendarSource
from app.models.limits import LinkVisit, RateCount
from app.models.partner_message import PartnerMessage
from app.models.profile import Profile
from app.models.rating import Point, Rating, SuspensionNotice
from app.models.session_file import SessionFile

__all__ = [
    "AuthSession",
    "AvailabilityWindow",
    "Booking",
    "BookingSetup",
    "BookingStatus",
    "BusyTime",
    "CallJoin",
    "CalendarSettings",
    "CalendarSource",
    "CancelReason",
    "KeptPoints",
    "LinkVisit",
    "NoticeKind",
    "PartnerMessage",
    "PasswordResetToken",
    "PendingNotice",
    "PendingRegistration",
    "Point",
    "Profile",
    "ProposalKind",
    "RateCount",
    "Rating",
    "SessionFile",
    "SessionProposal",
    "SetupAgreement",
    "SetupProposal",
    "Slot",
    "SuspensionNotice",
    "User",
]

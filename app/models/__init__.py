"""All tables; importing this module registers them on Base.metadata (used by Alembic)."""

from app.models.account import AuthSession, PasswordResetToken, PendingRegistration, User
from app.models.booking import (
    Booking,
    BookingSetup,
    BookingStatus,
    CancelReason,
    NoticeKind,
    PendingNotice,
    SetupAgreement,
    Slot,
)
from app.models.calendar import AvailabilityWindow, BusyTime, CalendarSettings, CalendarSource
from app.models.limits import RateCount
from app.models.profile import Profile
from app.models.rating import Point, Rating, SuspensionNotice

__all__ = [
    "AuthSession",
    "AvailabilityWindow",
    "Booking",
    "BookingSetup",
    "BookingStatus",
    "BusyTime",
    "CalendarSettings",
    "CalendarSource",
    "CancelReason",
    "NoticeKind",
    "PasswordResetToken",
    "PendingNotice",
    "PendingRegistration",
    "Point",
    "Profile",
    "RateCount",
    "Rating",
    "SetupAgreement",
    "Slot",
    "SuspensionNotice",
    "User",
]

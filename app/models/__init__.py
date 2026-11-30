"""All tables; importing this module registers them on Base.metadata (used by Alembic)."""

from app.models.account import AuthSession, PasswordResetToken, PendingRegistration, User
from app.models.booking import (
    Booking,
    BookingSetup,
    BookingStatus,
    CancelReason,
    SetupAgreement,
    Slot,
)
from app.models.calendar import AvailabilityWindow, BusyTime, CalendarSettings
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
    "CancelReason",
    "PasswordResetToken",
    "PendingRegistration",
    "Point",
    "Profile",
    "Rating",
    "SetupAgreement",
    "Slot",
    "SuspensionNotice",
    "User",
]

"""Accounts, registrations and login sessions. FR-1, FR-2, FR-18, FR-23, FR-24."""

from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models._columns import Json, created_at, tz_datetime


class User(Base):
    """Exists only after the confirmation link was clicked (FR-2, FR-23)."""

    __tablename__ = "users"
    __table_args__ = (CheckConstraint("email = lower(email)", name="email_lower_case"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)  # @student.unisg.ch
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = created_at()
    # ADR-0006, NFR-5: when the student accepted the notice on what Zoom receives. Asked once,
    # before the first video call.
    call_notice_at: Mapped[datetime | None] = tz_datetime(nullable=True)


class PendingRegistration(Base):
    """Confirmed onboarding profile waiting for the e-mail link; deleted after 24 h (FR-23)."""

    __tablename__ = "pending_registrations"
    __table_args__ = (CheckConstraint("email = lower(email)", name="email_lower_case"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    profile: Mapped[dict] = mapped_column(Json)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = created_at()
    expires_at: Mapped[datetime] = tz_datetime(index=True)


class AuthSession(Base):
    """Server-side login session; the cookie holds only the random token (FR-24, NFR-1)."""

    __tablename__ = "auth_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = created_at()
    expires_at: Mapped[datetime] = tz_datetime()


class PasswordResetToken(Base):
    """FR-24: one-time link, valid 1 h."""

    __tablename__ = "password_reset_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = tz_datetime()
    used_at: Mapped[datetime | None] = tz_datetime(nullable=True)

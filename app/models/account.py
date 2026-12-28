"""Accounts, registrations and login sessions. FR-1, FR-2, FR-18, FR-23, FR-24."""

from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models._columns import Json, created_at, tz_datetime


class User(Base):
    """Exists only after the confirmation link was clicked (FR-2, FR-23). A deleted account (#52)
    keeps its row without address and password: slots, bookings, ratings and points point to it
    (RESTRICT), and the others' history and scores stay as they were."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("email = lower(email)", name="email_lower_case"),
        # #120: one account per mailbox at ETH, also if both of its addresses are confirmed at the
        # same moment; the rule of domain.universities.mailbox, for the database.
        Index(
            "uq_users_mailbox",
            text("replace(email, '@student.ethz.ch', '@ethz.ch')"),
            unique=True,
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # of a university (domain/universities.py); None once deleted (#52), so it can register again
    email: Mapped[str | None] = mapped_column(String(254), unique=True, nullable=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = created_at()
    # ADR-0006, NFR-5: when the student accepted the notice on what Zoom receives. Asked once,
    # before the first video call.
    call_notice_at: Mapped[datetime | None] = tz_datetime(nullable=True)
    # Since when Brevo drops every mail to the address, e.g. after «Unsubscribe» in one of them
    # (app/services/mail_blocks.py); set and cleared by the tick, cleared when the student lifts it.
    mail_blocked_at: Mapped[datetime | None] = tz_datetime(nullable=True)
    deleted_at: Mapped[datetime | None] = tz_datetime(nullable=True)  # #52


class KeptPoints(Base):
    """#52 (weekly of 2.12.2026): deleting the account does not get rid of blacklist points. While
    they count, or a no-show can still be reported, an HMAC of the address stays with the deleted
    account; registering the address again brings the points back (app/services/accounts.py).
    One row per deleted account: an address deleted twice has two, and all of them go to the next
    account of that address (security review of #52: with one row per address, a second deletion
    failed with 500, and points of the account in between got lost). The tick deletes the rows of
    an address once nothing of them can count any more and no account of the address lives (the
    blacklist page of the new one names old partners through them, review of #73 by CS 1)."""

    __tablename__ = "kept_points"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), primary_key=True, autoincrement=False
    )
    email_key: Mapped[str] = mapped_column(String(64), index=True)  # HMAC, not SHA-256
    # the newest account of the same address: a no-show reported later goes there (accounts.py)
    successor_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = created_at()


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

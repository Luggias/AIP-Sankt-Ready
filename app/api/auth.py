"""Registration, confirmation, login, logout, password reset. FR-1, FR-2, FR-23, FR-24.

Responses never reveal whether an address has an account: registration and reset requests
always answer 202, and a failed login says only that e-mail or password is wrong.
"""

from datetime import timedelta
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, select

from app.auth import CurrentUser, end_session, public, start_session
from app.config import get_settings
from app.db import DbSession, utcnow
from app.models import AuthSession, PasswordResetToken, PendingRegistration, Profile, User
from app.schemas import (
    Accepted,
    ConfirmIn,
    LoginIn,
    MeOut,
    ProfileOut,
    RegisterIn,
    ResetConfirmIn,
    ResetRequestIn,
    normalize_hsg_email,
)
from app.services import rate_limit
from app.services.email import (
    EmailSender,
    already_registered_mail,
    confirmation_mail,
    get_email_sender,
    password_reset_mail,
)
from app.services.security import (
    DUMMY_HASH,
    hash_password,
    hash_token,
    new_token,
    verify_password,
)

router = APIRouter(tags=["auth"])
Mailer = Annotated[EmailSender, Depends(get_email_sender)]

CONFIRMATION_VALID = timedelta(hours=24)  # FR-23
RESET_VALID = timedelta(hours=1)  # FR-24

INVALID_LINK = "This link is invalid or has expired."


def _link(path: str, **params: str) -> str:
    base = get_settings().app_base_url.rstrip("/")
    return f"{base}{path}?{urlencode(params)}" if params else f"{base}{path}"


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _limit_mails(request: Request, email: str) -> None:
    """At most a few mails per address and IP, so nobody can flood an inbox through us."""
    keys = [(rate_limit.mails_by_email, email), (rate_limit.mails_by_ip, _client_ip(request))]
    if any(limiter.blocked(key) for limiter, key in keys):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many e-mails. Try again later.")
    for limiter, key in keys:
        limiter.hit(key)


def me_out(user: User, profile: Profile | None) -> MeOut:
    return MeOut(
        id=user.id,
        email=user.email,
        profile=ProfileOut.model_validate(profile) if profile else None,
    )


@router.post("/auth/register", status_code=status.HTTP_202_ACCEPTED)
@public
def register(body: RegisterIn, request: Request, db: DbSession, mailer: Mailer) -> Accepted:
    """FR-18, FR-23, FR-24: keep the confirmed profile and send the confirmation link."""
    _limit_mails(request, body.email)
    if db.scalar(select(User.id).where(User.email == body.email)) is not None:
        mailer.send(already_registered_mail(body.email, _link("/login"), _link("/forgot-password")))
        return Accepted()

    # A second registration before confirming replaces the first one (new link, new 24 h).
    db.execute(delete(PendingRegistration).where(PendingRegistration.email == body.email))
    token, token_hash = new_token()
    db.add(
        PendingRegistration(
            email=body.email,
            password_hash=hash_password(body.password),
            profile=body.profile.model_dump(mode="json"),
            token_hash=token_hash,
            expires_at=utcnow() + CONFIRMATION_VALID,
        )
    )
    db.commit()
    mailer.send(confirmation_mail(body.email, _link("/confirm", token=token)))
    return Accepted()


@router.post("/auth/confirm", status_code=status.HTTP_201_CREATED)
@public
def confirm(body: ConfirmIn, response: Response, db: DbSession) -> MeOut:
    """FR-2, FR-23: the link was clicked, so the account and profile are created now."""
    pending = db.scalar(
        select(PendingRegistration).where(
            PendingRegistration.token_hash == hash_token(body.token),
            PendingRegistration.expires_at > utcnow(),
        )
    )
    if pending is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, INVALID_LINK)
    if db.scalar(select(User.id).where(User.email == pending.email)) is not None:
        db.delete(pending)
        db.commit()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, INVALID_LINK)

    user = User(email=pending.email, password_hash=pending.password_hash)
    db.add(user)
    db.flush()
    data = ProfileOut.model_validate(pending.profile).model_dump(mode="json")
    profile = Profile(student_id=user.id, **data)
    db.add(profile)
    db.delete(pending)
    start_session(db, response, user)
    db.commit()
    return me_out(user, profile)


@router.post("/auth/login")
@public
def login(body: LoginIn, request: Request, response: Response, db: DbSession) -> MeOut:
    """FR-24: log in with HSG address and password."""
    email = body.email.strip().lower()
    ip = _client_ip(request)
    if rate_limit.login_failures_by_email.blocked(email) or rate_limit.login_failures_by_ip.blocked(
        ip
    ):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "Too many attempts. Try again in 15 minutes."
        )

    user = db.scalar(select(User).where(User.email == email))
    # Always run one argon2 check, so the response time is the same for unknown addresses.
    valid = verify_password(user.password_hash if user else DUMMY_HASH, body.password)
    if user is None or not valid:
        rate_limit.login_failures_by_email.hit(email)
        rate_limit.login_failures_by_ip.hit(ip)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-mail or password is wrong.")

    rate_limit.login_failures_by_email.reset(email)
    start_session(db, response, user)
    db.commit()
    return me_out(user, db.get(Profile, user.id))


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
@public
def logout(request: Request, response: Response, db: DbSession) -> None:
    end_session(request, db, response)
    db.commit()


@router.post("/auth/password-reset", status_code=status.HTTP_202_ACCEPTED)
@public
def request_password_reset(
    body: ResetRequestIn, request: Request, db: DbSession, mailer: Mailer
) -> Accepted:
    """FR-24: send a reset link if the address has an account; answer the same either way."""
    try:
        email = normalize_hsg_email(body.email)
    except ValueError:
        return Accepted()
    _limit_mails(request, email)
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        return Accepted()

    # Only the newest link works.
    db.execute(
        delete(PasswordResetToken).where(
            PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None)
        )
    )
    token, token_hash = new_token()
    db.add(
        PasswordResetToken(
            user_id=user.id, token_hash=token_hash, expires_at=utcnow() + RESET_VALID
        )
    )
    db.commit()
    mailer.send(password_reset_mail(email, _link("/reset-password", token=token)))
    return Accepted()


@router.post("/auth/password-reset/confirm", status_code=status.HTTP_204_NO_CONTENT)
@public
def confirm_password_reset(body: ResetConfirmIn, db: DbSession) -> None:
    """FR-24: set the new password; the link works once and logs out every device."""
    now = utcnow()
    reset = db.scalar(
        select(PasswordResetToken).where(
            PasswordResetToken.token_hash == hash_token(body.token),
            PasswordResetToken.expires_at > now,
            PasswordResetToken.used_at.is_(None),
        )
    )
    if reset is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, INVALID_LINK)
    user = db.get(User, reset.user_id)
    user.password_hash = hash_password(body.password)
    reset.used_at = now
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    db.commit()


@router.get("/me")
def me(user: CurrentUser, db: DbSession) -> MeOut:
    return me_out(user, db.get(Profile, user.id))

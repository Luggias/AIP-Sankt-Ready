"""Registration, confirmation, login, logout, password reset. FR-1, FR-2, FR-23, FR-24.

Responses never reveal whether an address has an account: registration and reset requests
always answer 202, and a failed login says only that e-mail or password is wrong.
"""

import logging
from datetime import timedelta
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from sqlalchemy import Connection, Engine, delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import CurrentUser, end_session, public, set_session_cookie, start_session
from app.config import get_settings
from app.db import DbSession, ReleasingRoute, release, utcnow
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
    normalize_university_email,
)
from app.services import accounts, rate_limit
from app.services.email import (
    EmailSender,
    Mail,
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
from domain import programmes, universities
from domain import semester as hsg
from domain.zones import ZURICH

log = logging.getLogger(__name__)
router = APIRouter(tags=["auth"], route_class=ReleasingRoute)
Mailer = Annotated[EmailSender, Depends(get_email_sender)]

CONFIRMATION_VALID = timedelta(hours=24)  # FR-23
RESET_VALID = timedelta(hours=1)  # FR-24

INVALID_LINK = "This link is invalid or has expired."
WRONG_CONFIRM_PASSWORD = "This is not the password you chose when you signed up."


def _link(path: str, **params: str) -> str:
    base = get_settings().app_base_url.rstrip("/")
    return f"{base}{path}?{urlencode(params)}" if params else f"{base}{path}"


def _account_of(db: Session, email: str) -> User | None:
    """The account of an address, also under the other address of the same mailbox (#120, ETH):
    one person, one account (uq_users_mailbox)."""
    return db.scalar(select(User).where(User.email.in_(universities.same_mailbox(email))))


TOO_MANY_MAILS = "Too many e-mails. Try again in an hour."
TOO_MANY_MAILS_TODAY = "Too many e-mails from this network today. Try again tomorrow."
MAIL_FAILED = "We could not send the e-mail. Try again in a few minutes."
# A sign-up or reset counts on both: the 80 of all account mails, and the 65 of them any request
# can use; the last 15 are kept for resets (rate_limit.open_account_mails_total)
OPEN_ACCOUNT_MAILS = [
    (rate_limit.account_mails_total, "all"),
    (rate_limit.open_account_mails_total, "all"),
]


def _check_mail_limits(request: Request, email: str, *, reset: bool = False) -> bool:
    """Raise 429/503 for the requester's own excess; return False if the mail must be skipped
    silently (the inbox of ``email`` had enough today, maybe because of someone else).

    Every request that gets past the 429 counts on the limit of its IP, also one refused with 503
    or skipped (second review of PR #35 by CS 2): before, only a mail that went counted, so a
    machine could send requests into a full budget without end. So does the limit of the IP per
    day (fourth review): one machine cannot use up the 65 of everyone alone. The 503 for a full
    budget is for sign-ups only: a reset answers 202 all the same (``reset``,
    request_password_reset).

    The request holds no connection here: require_login gave it back (auth._session_user), and
    blocked() can wait up to 5 s for the pool of the budgets (fourth review of PR #35 by CS 2)."""
    email = universities.mailbox(email)  # both addresses of one ETH inbox count together (#120)
    ip = rate_limit.client_ip(request)
    own = rate_limit.mails_by_account_and_ip.blocked(f"{email}|{ip}")
    if own or rate_limit.mails_by_ip.blocked(ip):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, TOO_MANY_MAILS)
    if rate_limit.mails_by_ip_day.blocked(ip):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, TOO_MANY_MAILS_TODAY)
    rate_limit.mails_by_ip.hit(ip)
    rate_limit.mails_by_ip_day.hit(ip)
    if not reset and rate_limit.open_account_mails_total.blocked("all"):
        log.error("Daily mail budget used up or not readable; no mail sent")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, MAIL_FAILED)
    return not rate_limit.mails_by_account.blocked(email)


def _count_for(request: Request, to: str) -> None:
    to = universities.mailbox(to)  # as in _check_mail_limits
    ip = rate_limit.client_ip(request)
    rate_limit.mails_by_account_and_ip.hit(f"{to}|{ip}")
    rate_limit.mails_by_account.hit(to)


def _send(request: Request, mailer: EmailSender, mail: Mail, to: str) -> None:
    """Send and count a sign-up mail. A provider error becomes a clear 503 instead of a 500, and
    is not counted, so trying again is possible (review of package B).

    The daily budget is checked and counted in one step before sending (#32): with blocked()
    first and hit() after, sign-ups at the same moment all passed the check. Only on the account
    mails, not on mails_total, so the caps together stay at 280 (rate_limit.py).

    The caller has released its connection (db.release): counting can wait for the pool of the
    budgets, and Brevo takes its time (third review of PR #35 by CS 2)."""
    if not rate_limit.try_hit_all(*OPEN_ACCOUNT_MAILS):
        log.error("Daily mail budget for sign-up and reset used up or not countable; no mail")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, MAIL_FAILED)
    try:
        mailer.send(mail)
    except Exception:
        for limiter, key in OPEN_ACCOUNT_MAILS:
            limiter.undo(key)
        log.exception("Sending %r failed", mail.subject)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, MAIL_FAILED) from None
    _count_for(request, to)


def _send_reset_link(
    bind: Engine | Connection, mailer: EmailSender, user_id: int, to: str, counted: bool
) -> None:
    """FR-24, after the answer (a background task): write the link and send it. Before, the
    answer waited for Brevo (second review of PR #35 by CS 2) and for writing the link (third
    review: about 1 ms) only for an address with an account, so its time told which ones have
    one; so did a 503 when Brevo failed. A failure is logged, and the mail not counted. On a
    session of its own: the request's session is closed by now.

    ``counted``: the request counted the mail on the 65 that any request can use. If they were
    used up, it takes one of the 15 kept for resets here, after the answer, so the answer does not
    tell (fourth review of PR #35 by CS 2, rate_limit.open_account_mails_total)."""
    paid = OPEN_ACCOUNT_MAILS if counted else OPEN_ACCOUNT_MAILS[:1]
    if not counted and not rate_limit.account_mails_total.try_hit("all"):
        log.error("Mail budget for resets used up or not countable; no reset link sent")
        return
    try:
        with Session(bind) as db:
            # Only the newest link works.
            db.execute(
                delete(PasswordResetToken).where(
                    PasswordResetToken.user_id == user_id, PasswordResetToken.used_at.is_(None)
                )
            )
            token, token_hash = new_token()
            db.add(
                PasswordResetToken(
                    user_id=user_id, token_hash=token_hash, expires_at=utcnow() + RESET_VALID
                )
            )
            db.commit()
        mail = password_reset_mail(to, _link("/reset-password", token=token))
        mailer.send(mail)
    except Exception:
        for limiter, key in paid:
            limiter.undo(key)
        log.exception("Sending the reset link failed")


def me_out(user: User, profile: Profile | None) -> MeOut:
    return MeOut(
        id=user.id,
        email=user.email,
        university=profile.university if profile else None,
        profile=ProfileOut.model_validate(profile) if profile else None,
        mail_blocked_at=user.mail_blocked_at,
    )


@router.post("/auth/register", status_code=status.HTTP_202_ACCEPTED)
@public
def register(body: RegisterIn, request: Request, db: DbSession, mailer: Mailer) -> Accepted:
    """FR-18, FR-23, FR-24: keep the confirmed profile and send the confirmation link."""
    if not _check_mail_limits(request, body.email):
        return Accepted()
    # argon2 for every address, so the time of the answer does not tell that one has an account
    # (second review of PR #35 by CS 2); before the query, so no connection waits for it (third)
    password_hash = hash_password(body.password)
    if _account_of(db, body.email) is not None:
        release(db)  # nothing held while the mail is counted and sent (db.release)
        mail = already_registered_mail(body.email, _link("/login"), _link("/forgot-password"))
        _send(request, mailer, mail, body.email)
        return Accepted()

    # A second registration before confirming replaces the first one (new link, new 24 h).
    same = universities.same_mailbox(body.email)
    db.execute(delete(PendingRegistration).where(PendingRegistration.email.in_(same)))
    token, token_hash = new_token()
    db.add(
        PendingRegistration(
            email=body.email,
            password_hash=password_hash,
            profile=body.profile.model_dump(mode="json"),
            token_hash=token_hash,
            expires_at=utcnow() + CONFIRMATION_VALID,
        )
    )
    try:
        db.commit()
    except IntegrityError:  # a second registration for the address arrived at the same moment
        db.rollback()
        return Accepted()
    _send(
        request, mailer, confirmation_mail(body.email, _link("/confirm", token=token)), body.email
    )
    return Accepted()


@router.post("/auth/confirm", status_code=status.HTTP_201_CREATED)
@public
def confirm(body: ConfirmIn, response: Response, db: DbSession) -> MeOut:
    """FR-2, FR-23: the link was clicked, so the account and profile are created now.

    The student also enters the password chosen at registration (review of PR #3 by CS 2).
    Otherwise someone could register a stranger's address with their *own* password: the
    stranger clicks the link, and the account exists with a password the stranger does not
    know but the other person does.
    """
    valid = (
        PendingRegistration.token_hash == hash_token(body.token),
        PendingRegistration.expires_at > utcnow(),
    )
    found = db.scalar(select(PendingRegistration.password_hash).where(*valid))
    if found is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, INVALID_LINK)
    # argon2 may wait for its turn (security.MAX_PARALLEL_HASHES): checked without the row lock
    # and without a connection, else further clicks on the link waited in Postgres, each with a
    # connection of the pool (review of #108 by CS 2). Then lock and look again.
    release(db)
    right = verify_password(found, body.password)
    pending = db.scalar(
        select(PendingRegistration)
        .where(*valid)
        # Postgres: a second confirm of the same link waits here until the first is done,
        # then finds nothing (review of package B).
        .with_for_update()
    )
    if pending is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, INVALID_LINK)
    if not right:
        rate_limit.confirm_by_link.hit(pending.token_hash)
        if rate_limit.confirm_by_link.blocked(pending.token_hash):
            # Too many wrong passwords: the link is used up, the person registers again.
            db.delete(pending)
            db.commit()
            raise HTTPException(status.HTTP_400_BAD_REQUEST, INVALID_LINK)
        db.rollback()  # release the row lock
        raise HTTPException(status.HTTP_400_BAD_REQUEST, WRONG_CONFIRM_PASSWORD)
    university = universities.of_email(pending.email)
    # no university: taken off the list within the 24 h of the link
    if university is None or _account_of(db, pending.email) is not None:
        db.delete(pending)
        db.commit()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, INVALID_LINK)

    user = User(email=pending.email, password_hash=pending.password_hash)
    db.add(user)
    try:
        db.flush()
    except IntegrityError:  # the other address of the same mailbox was confirmed in parallel
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, INVALID_LINK) from None
    answers = pending.profile
    if "level" not in answers:  # registered before #120: a programme of the HSG list
        known = programmes.level_of(answers["programme"]) or programmes.Level.OTHER
        answers = answers | {"level": known.value}
    data = ProfileOut.model_validate(answers).model_dump(mode="json")
    profile = Profile(student_id=user.id, university_key=university.key, **data)
    # The semester was entered at registration, up to 24 h ago: it counts from then, also when a
    # new HSG semester began in between (#18).
    profile.semester_term = hsg.term_of(pending.created_at.astimezone(ZURICH).date())
    db.add(profile)
    db.delete(pending)
    accounts.restore(db, user)  # #52: deleting the account did not take the points along
    token = start_session(db, user)
    try:
        db.commit()
    except IntegrityError:  # the same address was confirmed in parallel
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, INVALID_LINK) from None
    set_session_cookie(response, token)
    return me_out(user, profile)


@router.post("/auth/login")
@public
def login(body: LoginIn, request: Request, response: Response, db: DbSession) -> MeOut:
    """FR-24: log in with the address of the university and the password."""
    # one key for both forms of an ETH address (universities.mailbox), so guesses count together
    email = universities.mailbox(body.email)
    ip = rate_limit.client_ip(request)
    # Keyed by address and IP: a stranger guessing passwords locks only their own machine,
    # never the student (review of package B). See app/services/rate_limit.py.
    limits = [
        (rate_limit.login_by_account_and_ip, f"{email}|{ip}"),
        (rate_limit.login_by_account, email),
        (rate_limit.login_by_ip, ip),
    ]
    if any(limiter.blocked(key) for limiter, key in limits):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "Too many attempts. Try again in 15 minutes."
        )

    user = _account_of(db, email)
    # The check may wait for a turn (security.MAX_PARALLEL_HASHES): with 50 logins at once, each
    # holding its connection, the 15 of the pool were gone for every other request too.
    release(db)
    # Always run one argon2 check, so the response time is the same for unknown addresses.
    valid = verify_password(user.password_hash if user else DUMMY_HASH, body.password)
    if user is None or not valid:
        for limiter, key in limits:
            limiter.hit(key)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-mail or password is wrong.")

    rate_limit.login_by_account_and_ip.reset(f"{email}|{ip}")
    token = start_session(db, user)
    db.commit()
    set_session_cookie(response, token)
    return me_out(user, db.get(Profile, user.id))


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
@public
def logout(request: Request, response: Response, db: DbSession) -> None:
    end_session(request, db, response)
    db.commit()


@router.post("/auth/password-reset", status_code=status.HTTP_202_ACCEPTED)
@public
def request_password_reset(
    body: ResetRequestIn,
    request: Request,
    db: DbSession,
    mailer: Mailer,
    later: BackgroundTasks,
) -> Accepted:
    """FR-24: send a reset link if the address has an account; answer the same either way, also
    in time: the request only reads and counts, the link is written and sent after the answer
    (_send_reset_link)."""
    try:
        email = normalize_university_email(body.email)
    except ValueError:
        return Accepted()
    if not _check_mail_limits(request, email, reset=True):
        return Accepted()
    user = _account_of(db, email)
    # to the address of the account: at ETH it may be the other form of the one typed here
    user_id, to = (user.id, user.email) if user else (None, email)
    release(db)  # nothing held while the mail is counted (db.release)
    # Counted for every address (review of PR #35 by CS 2): otherwise the budget, and the 3 per
    # hour of one address, ran out only for addresses with an account, and the answers told which
    # ones have one. When the 65 are used up, the answer is 202 all the same (fourth review), and
    # a reset for an address with an account takes one of the 15 kept for resets, after it.
    counted = rate_limit.try_hit_all(*OPEN_ACCOUNT_MAILS)
    _count_for(request, email)
    if user_id is not None:
        later.add_task(_send_reset_link, db.get_bind(), mailer, user_id, to, counted)
    return Accepted()


@router.post("/auth/password-reset/confirm", status_code=status.HTTP_204_NO_CONTENT)
@public
def confirm_password_reset(body: ResetConfirmIn, db: DbSession) -> None:
    """FR-24: set the new password; the link works once and logs out every device."""
    now = utcnow()
    valid = (
        PasswordResetToken.token_hash == hash_token(body.token),
        PasswordResetToken.expires_at > now,
        PasswordResetToken.used_at.is_(None),
    )
    # Hashed only for a valid link (this route has no rate limit, made-up links must cost no
    # argon2), and without the row lock and a connection, since argon2 may wait for its turn
    # (security.MAX_PARALLEL_HASHES, review of #108 by CS 2). Then lock and look again.
    if db.scalar(select(PasswordResetToken.id).where(*valid)) is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, INVALID_LINK)
    release(db)
    password_hash = hash_password(body.password)
    reset = db.scalar(
        select(PasswordResetToken)
        .where(*valid)
        # Postgres: a second request with the same link waits here, then finds it used
        # (review of PR #3 by CS 2: the link must work strictly once).
        .with_for_update()
    )
    if reset is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, INVALID_LINK)
    user = db.get(User, reset.user_id)
    user.password_hash = password_hash
    reset.used_at = now
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    db.commit()


@router.get("/me")
def me(user: CurrentUser, db: DbSession) -> MeOut:
    return me_out(user, db.get(Profile, user.id))

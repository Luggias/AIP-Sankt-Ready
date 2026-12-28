"""Edit one's own profile after the onboarding (CS 2, package P). FR-3, FR-3a, FR-3b.

The same rules as in the registration (``ProfileIn``): full name, programme and its level,
semester 1-20, at least one track and language. Tier counts are never accepted; the server
derives them from the internship firms (FR-3b), as when the account was created. The page
sends the semester only when the student changed it (``ProfileUpdate``).
"""

import logging
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import or_, select

from app.api import bookings
from app.api.auth import Mailer, me_out
from app.api.slots import lock_student
from app.auth import SESSION_COOKIE, CurrentUser
from app.db import DbSession, ReleasingRoute, release, utcnow
from app.models import Booking, BookingStatus, Profile, Slot, User
from app.schemas import DeleteAccountIn, MeOut, ProfileOut, ProfileUpdate
from app.services import accounts, rate_limit
from app.services.mail_blocks import BrevoBlocklist, get_blocklist
from app.services.security import verify_password
from domain import universities

log = logging.getLogger(__name__)
router = APIRouter(tags=["profile"], route_class=ReleasingRoute)


@router.put("/me/profile")
def update_profile(body: ProfileUpdate, user: CurrentUser, db: DbSession) -> MeOut:
    """Replace the whole profile with what the student confirmed on the profile page; the
    semester only if they changed it, otherwise it keeps counting (ProfileUpdate)."""
    profile = db.get(Profile, user.id)
    fields = body.model_dump(mode="json")
    keep_semester = body.semester is None
    if keep_semester:
        if profile is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Enter your semester.")
        fields["semester"] = profile.semester
    data = ProfileOut.model_validate(fields).model_dump(mode="json")
    if keep_semester:
        del data["semester"]
    if profile is None:  # every confirmed account has one; kept safe for old test data
        found = universities.of_email(user.email or "")
        profile = Profile(student_id=user.id, university_key=found.key if found else "", **data)
        db.add(profile)
    else:
        for field, value in data.items():
            setattr(profile, field, value)
    db.commit()
    return me_out(user, profile)


MAIL_SERVICE_DOWN = "Our mail service could not be reached. Try again in a few minutes."
TOO_MANY_LIFTS = "Too many tries. Try again in 15 minutes."


@router.delete("/me/mail-block")
def lift_mail_block(
    user: CurrentUser,
    db: DbSession,
    blocklist: Annotated[BrevoBlocklist | None, Depends(get_blocklist)],
) -> MeOut:
    """«Receive e-mails again» on the overview: takes the student's own address off Brevo's block
    list (app/services/mail_blocks.py). Brevo is asked only while the tick found the address on
    it, so pressing again asks nothing; without Brevo (locally) only the time is cleared. At most
    5 tries in 15 minutes reach Brevo (rate_limit.mail_unblocks_by_user)."""
    if user.mail_blocked_at is not None and blocklist is not None:
        if not rate_limit.mail_unblocks_by_user.try_hit(str(user.id)):
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, TOO_MANY_LIFTS)
        release(db)  # no connection held while Brevo answers (db.release)
        try:
            blocklist.unblock(user.email or "")
        except httpx.HTTPError:
            log.exception("Lifting the block at Brevo failed for user %s", user.id)
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, MAIL_SERVICE_DOWN) from None
    user.mail_blocked_at = None
    db.commit()
    return me_out(user, db.get(Profile, user.id))


WRONG_PASSWORD = "The password is wrong. Your account was not deleted."
TOO_MANY = "Too many wrong passwords. Try again in 15 minutes."
STILL_BOOKING = (
    "A session was booked meanwhile, so your account was not deleted. Your free slots are"
    " withdrawn and the sessions found until then cancelled; try again."
)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(
    body: DeleteAccountIn, response: Response, user: CurrentUser, db: DbSession, mailer: Mailer
) -> None:
    """#52: delete one's own account (app/services/accounts.py says what goes and what stays).

    The coming sessions are cancelled first, each like FR-10: the partner gets the mail and the
    removal of the calendar entry, and a late cancellation its point, which stays with the address
    like every other point. A session that has started is not cancelled; it stays in the
    partner's history like the past ones. Then the account is erased and logged out."""
    key = str(user.id)
    if rate_limit.delete_account_by_user.blocked(key):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, TOO_MANY)
    if not verify_password(user.password_hash or "", body.password):
        rate_limit.delete_account_by_user.hit(key)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, WRONG_PASSWORD)

    # First the free slots go, under the lock of the student and committed: book() locks both
    # students, so no session comes in after this (review of #73 by CS 1). Each cancellation
    # commits (FR-10, with mail and point), which releases the lock; so the coming sessions are
    # read again under it until none is left, and erase follows under the same lock. Should one
    # still come in every round (one's own booking in another tab), 409 rather than erasing an
    # account with an active session.
    lock_student(db, user.id)
    accounts.withdraw_free_slots(db, user.id, utcnow())
    db.commit()
    for round_ in range(6):
        lock_student(db, user.id)
        coming = db.scalars(
            select(Booking.id)
            .join(Slot, Slot.id == Booking.slot_id)
            .where(
                Booking.status == BookingStatus.ACTIVE,
                Slot.start > utcnow(),
                or_(Booking.booker_id == user.id, Slot.owner_id == user.id),
            )
        ).all()
        if not coming:
            break
        if round_ == 5:  # five rounds cancelled, and still one comes
            db.rollback()
            raise HTTPException(status.HTTP_409_CONFLICT, STILL_BOOKING)
        for booking_id in coming:
            try:
                bookings.cancel(booking_id, user, db, mailer)
            except HTTPException:  # cancelled by the partner meanwhile, or it just started
                db.rollback()

    accounts.erase(db, db.get(User, user.id), utcnow())
    db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")

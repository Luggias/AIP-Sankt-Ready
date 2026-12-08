"""Video call in the app (ADR-0006, an extension of FR-11): the token for the Zoom Video SDK.

Only the two students of an active booking whose setup chose the video call get a token, only
from 15 minutes before the start (#76) until 30 after the planned end, and not while suspended
(FR-28); at most 60 an hour per student (rate_limit.call_tokens_by_student). The slot owner is
host. Before the first call, each student accepts once the notice on what Zoom receives (NFR-5);
the page shows it, the server checks it. The first token of each student is kept (``CallJoin``,
A12): who got one before a no-show could be reported cannot be reported (ratings.py). The page
asks for it only on "Join"; its preview asks ``call-check``, which answers the same but gives no
token and keeps no join: who only opened the page has not joined (re-review of #62 by CS 2).

The call does not wait until both agreed to the setup (FR-12), on purpose (review of PR #23 by
CS 2): agreeing is closed once the session starts, so a change shortly before the start would lock
the call for good. Sessions booked more than 24 h ahead are cancelled anyway without both
agreements; the status on the session page shows who still has to agree.
"""

from datetime import datetime

from fastapi import APIRouter, HTTPException, status

from app.api.setup import active_session
from app.api.slots import lock_student
from app.auth import CurrentUser
from app.config import get_settings
from app.db import DbSession, ReleasingRoute, utcnow
from app.models import Booking, BookingSetup, CallJoin, Profile, Slot, User
from app.schemas import CallCheckOut, CallTokenIn, CallTokenOut
from app.services import rate_limit, rules, video_call

router = APIRouter(tags=["call"], route_class=ReleasingRoute)


def _may_join(booking_id: int, body: CallTokenIn, user: User, db) -> tuple[Booking, Slot, datetime]:
    """Whether the student may join the call now (see the top), with the notice accepted if
    ``body`` does so; otherwise the HTTP error. The booking stays locked until the commit."""
    settings = get_settings()
    if not rate_limit.call_tokens_by_student.try_hit(str(user.id)):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many tries to join the call. Try again later.",
        )
    # The student first, then the booking, as accepting a new time does (session_changes.py): the
    # first token changes the student's own row (call_notice_at), which would otherwise wait for
    # that lock while holding the booking (deadlock, re-review of #62 by CS 2). The booking locked
    # like saving a setup: the first two requests must not create two session names.
    lock_student(db, user.id)
    booking, slot = active_session(db, booking_id, user.id, lock=True)
    setup = db.get(BookingSetup, booking.id)
    if setup is None or not setup.video_call:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "This session has no video call in Sankt Ready."
        )
    if not settings.video_call_enabled:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "The video call is not available right now. Agree on a meeting link instead.",
        )
    now = utcnow()
    if user.id in rules.suspended_students(db, now):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You are suspended and cannot join.")
    opens, closes = video_call.window(slot.start, slot.duration_minutes)
    if now < opens:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"The call opens {video_call.OPENS_MINUTES} minutes before the start.",
        )
    if now > closes or booking.ended_at is not None:  # #54: one of the two ended it early
        raise HTTPException(status.HTTP_409_CONFLICT, "The call has ended.")
    if user.call_notice_at is None:
        if not body.accept_notice:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "Read and accept the notice on Zoom first."
            )
        user.call_notice_at = now
    return booking, slot, now


def _first_name(db, user: User) -> str:
    return db.get(Profile, user.id).name.split(" ")[0]


@router.post("/bookings/{booking_id}/call-check")
def call_check(
    booking_id: int, body: CallTokenIn, user: CurrentUser, db: DbSession
) -> CallCheckOut:
    """For the preview of the call page: the answer the token would get now, and the notice
    accepted, but no token and no join kept (see the top). Counts towards the limit like one."""
    _may_join(booking_id, body, user, db)
    name = _first_name(db, user)
    db.commit()
    return CallCheckOut(name=name)


@router.post("/bookings/{booking_id}/call-token")
def call_token(
    booking_id: int, body: CallTokenIn, user: CurrentUser, db: DbSession
) -> CallTokenOut:
    """The token for the Zoom Video SDK, on "Join"; the first one is kept as a join (A12)."""
    booking, slot, now = _may_join(booking_id, body, user, db)
    settings = get_settings()
    if booking.call_topic is None:
        booking.call_topic = video_call.new_topic()
    if db.get(CallJoin, (booking.id, user.id)) is None:  # the first counts (under the lock)
        db.add(CallJoin(booking_id=booking.id, student_id=user.id, joined_at=now))
    role = video_call.HOST if user.id == slot.owner_id else video_call.PARTICIPANT
    token = video_call.sign_token(
        settings.zoom_sdk_key, settings.zoom_sdk_secret, booking.call_topic, role, now
    )
    topic = booking.call_topic
    name = _first_name(db, user)
    db.commit()
    return CallTokenOut(token=token, topic=topic, name=name)

"""Video call in the app (ADR-0006, an extension of FR-11): the token for the Zoom Video SDK.

Only the two students of an active booking whose setup chose the video call get a token, only
from 10 minutes before the start until 30 minutes after the planned end, and not while suspended
(FR-28); at most 60 an hour per student (rate_limit.call_tokens_by_student). The slot owner is
host. Before the first call, each student accepts once the notice on what Zoom receives (NFR-5);
the page shows it, the server checks it. The first token of each student is kept (``CallJoin``,
A12): who got one before a no-show could be reported cannot be reported (ratings.py).

The call does not wait until both agreed to the setup (FR-12), on purpose (review of PR #23 by
CS 2): agreeing is closed once the session starts, so a change shortly before the start would lock
the call for good. Sessions booked more than 24 h ahead are cancelled anyway without both
agreements; the status on the session page shows who still has to agree.
"""

from fastapi import APIRouter, HTTPException, status

from app.api.setup import active_session
from app.auth import CurrentUser
from app.config import get_settings
from app.db import DbSession, ReleasingRoute, utcnow
from app.models import BookingSetup, CallJoin, Profile
from app.schemas import CallTokenIn, CallTokenOut
from app.services import rate_limit, rules, video_call

router = APIRouter(tags=["call"], route_class=ReleasingRoute)


@router.post("/bookings/{booking_id}/call-token")
def call_token(
    booking_id: int, body: CallTokenIn, user: CurrentUser, db: DbSession
) -> CallTokenOut:
    settings = get_settings()
    if not rate_limit.call_tokens_by_student.try_hit(str(user.id)):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many tries to join the call. Try again later.",
        )
    # Locked like saving a setup: the first two requests must not create two session names.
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
        raise HTTPException(status.HTTP_409_CONFLICT, "The call opens 10 minutes before the start.")
    if now > closes or booking.ended_at is not None:  # #54: one of the two ended it early
        raise HTTPException(status.HTTP_409_CONFLICT, "The call has ended.")
    if user.call_notice_at is None:
        if not body.accept_notice:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "Read and accept the notice on Zoom first."
            )
        user.call_notice_at = now
    if booking.call_topic is None:
        booking.call_topic = video_call.new_topic()
    if db.get(CallJoin, (booking.id, user.id)) is None:  # the first counts (under the lock)
        db.add(CallJoin(booking_id=booking.id, student_id=user.id, joined_at=now))
    role = video_call.HOST if user.id == slot.owner_id else video_call.PARTICIPANT
    token = video_call.sign_token(
        settings.zoom_sdk_key, settings.zoom_sdk_secret, booking.call_topic, role, now
    )
    topic = booking.call_topic
    name = db.get(Profile, user.id).name.split(" ")[0]
    db.commit()
    return CallTokenOut(token=token, topic=topic, name=name)

"""Rating a session and reading one's ratings (CS 2, package G): FR-13 to FR-16, FR-26, NFR-2,
NFR-4.

The rules are BWL 3's (domain/ratings_blacklist.py); this route only loads, checks and stores.
A rating is written once and never changed or deleted (NFR-4): there is no PUT, PATCH or DELETE,
and tests/api/test_ratings.py checks that. A no-show report gives the other student a point in
the same transaction, dated at the start of the slot (point_from_rating); a suspension that
follows is applied by the tick (FR-29, jobs.suspension_cancellations).
"""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy.exc import IntegrityError

from app import repositories
from app.api.setup import active_session
from app.auth import CurrentUser
from app.config import get_settings
from app.db import DbSession, ReleasingRoute, utcnow
from app.models import BookingSetup, Profile, Slot
from app.schemas import (
    CriterionOut,
    RatingIn,
    RatingOut,
    ReceivedOut,
    ReceivedRatingOut,
    SubSheetOut,
)
from app.services import rules
from domain import ratings_blacklist
from domain import types as d

router = APIRouter(tags=["ratings"], route_class=ReleasingRoute)

ALREADY_RATED = "This session has already been rated by this student."
# Security reviews of package G: a no-show can only be reported when both students agreed to
# the current setup (FR-11, FR-12), which cannot change after the start. Without it the other
# student had no place or link to come to: a last-minute booking, a booking the tick never
# reminded, or a setup changed shortly before the start would otherwise let one student give the
# other 2 points (A12 in docs/threat-model.md). [Decision Lukas, 30.11.2026; proposed to BWL 3
# for validate_rating; there since issue #29 (BWL 3). Checked here as well as a second line of
# defence: the agreement message only if validate_rating did not already report it, so it never
# comes twice; the video-call message only when both agreed (without an agreement the setup cannot
# change any more after the start, so that is the reason to show).]
NO_AGREED_SETUP = ratings_blacklist.NO_SHOW_NEEDS_AGREED_SETUP  # one text for module and route
NO_VIDEO_CALL = (
    "A no-show cannot be reported: the video call in Sankt Ready was not available. You can "
    "still rate the session."
)


def no_show_allowed(
    owner_id: int, booker_id: int, agreed: set[int] | frozenset[int], setup: BookingSetup | None
) -> bool:
    """FR-26 with the rule above: both participants agreed to the current setup, and it was
    possible to attend it (a video call in the app needs the Zoom keys, security review). The
    route, the overview (no_show_from) and the blacklist page (provisional_until) all ask here.
    The keys are those of now, not of the session time (A12 in docs/threat-model.md)."""
    if not {owner_id, booker_id} <= set(agreed):
        return False
    return not (setup is not None and setup.video_call and not get_settings().video_call_enabled)


@router.get("/ratings/criteria")
def criteria() -> SubSheetOut:
    """FR-13: the criteria of the feedback sheet, their anchors and the scale (BWL 3's module).
    The same for everyone; behind the login like every route."""
    rb = ratings_blacklist
    return SubSheetOut(
        scale=rb.SUB_SCALE,
        comment_max=rb.SUB_COMMENT_MAX,
        general=list(rb.SUB_GENERAL),
        criteria={k: CriterionOut(**vars(c)) for k, c in rb.SUB_CRITERIA.items()},
        sheets={f: {t: list(keys) for t, keys in ts.items()} for f, ts in rb.SUB_FEEDBACK.items()},
    )


@router.post("/bookings/{booking_id}/rating", status_code=status.HTTP_201_CREATED)
def rate(booking_id: int, body: RatingIn, user: CurrentUser, db: DbSession) -> RatingOut:
    """FR-13: the student rates the other participant of an active (not cancelled) session,
    from its start until 7 days after its end. Anyone else gets 404, like for other sessions."""
    booking, slot = active_session(db, booking_id, user.id)
    partner = slot.owner_id if user.id == booking.booker_id else booking.booker_id
    rating = d.Rating(
        booking_id=booking.id,
        rater_id=user.id,
        rated_id=partner,
        submitted=utcnow(),
        **body.model_dump(exclude={"track", "sub_feedback"}),  # FR-13: not in BWL 3's type yet
    )
    domain_booking = repositories.to_domain_booking(db, booking, slot)
    existing = repositories.ratings_of_booking(db, booking.id)
    # FR-14: the answer to a second submit, whatever else is wrong. Checked here, not by the
    # wording of validate_rating's message, which BWL 3 may change (review of PR #28 by CS 1).
    if any(r.rater_id == user.id for r in existing):
        raise HTTPException(status.HTTP_409_CONFLICT, ALREADY_RATED)
    errors = ratings_blacklist.validate_rating(rating, domain_booking, existing)
    # FR-13: a track only with at least one criterion, as on the rating page; nothing shows it
    # alone, so a lone track is neither checked nor stored (independent review of #39's fixes).
    # Personal fit has the same criteria for every track: the page asks for none, none is stored.
    track = body.track if body.sub_feedback and slot.format is not d.Format.FIT else None
    sub_feedback = {k: p.model_dump(exclude_none=True) for k, p in body.sub_feedback.items()}
    rated = db.get(Profile, partner)  # FR-13: the track must be one of the partner's
    errors += rules.sub_feedback_errors(
        body.no_show, track, sub_feedback, rated.tracks if rated else [], slot.format
    )
    setup = db.get(BookingSetup, booking.id)
    # Since issue #29 validate_rating refuses a no-show without a setup both agreed to. The full
    # rule is still checked here as a second line of defence (A12): the video-call part, which
    # needs the app's settings, only when both agreed; the agreement only if validate_rating did
    # not report it already (same constant), so no message comes twice.
    if body.no_show and not no_show_allowed(
        slot.owner_id, booking.booker_id, domain_booking.agreed, setup
    ):
        if {slot.owner_id, booking.booker_id} <= set(domain_booking.agreed):
            errors.append(NO_VIDEO_CALL)
        elif NO_AGREED_SETUP not in errors:
            errors.append(NO_AGREED_SETUP)
    if errors:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, " ".join(errors))

    repositories.add_rating(db, rating, track.value if track else None, sub_feedback)
    point = ratings_blacklist.point_from_rating(rating, domain_booking)
    if point is not None:  # FR-26: 2 points for the other student
        repositories.add_point(db, point)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if not _is_double_rating(error):  # e.g. a foreign key: a real error, not the student's
            raise
        # FR-14: the same student sent it twice at the same moment
        raise HTTPException(status.HTTP_409_CONFLICT, ALREADY_RATED) from None
    return RatingOut(booking_id=booking.id, no_show=rating.no_show)


def _is_double_rating(error: IntegrityError) -> bool:
    """The unique constraint of one rating per rater and booking: named in the Postgres error,
    by its columns in the SQLite one."""
    text = str(error.orig)
    return "uq_ratings_booking_rater" in text or "ratings.booking_id, ratings.rater_id" in text


@router.get("/ratings/received")
def received(user: CurrentUser, db: DbSession) -> ReceivedOut:
    """FR-15, FR-16, NFR-2: the ratings the logged-in student received, with performance and
    feedback, and the public scores others see. A rating shows once the student has rated that
    session as well, or 7 days after it (repositories.ratings_received). There is no route for
    anyone else's ratings: others only ever see the scores (PersonOut.scores)."""
    rows = repositories.received_with_sessions(db, user.id, utcnow())
    sub = repositories.sub_feedback_received(db, user.id, [r.booking_id for r, _ in rows])
    return ReceivedOut(
        scores=ratings_blacklist.scores([r for r, _ in rows]),
        ratings=[received_out(r, slot, *sub.get(r.booking_id, (None, {}))) for r, slot in rows],
    )


def received_out(
    r: d.Rating, slot: Slot, track: str | None = None, sub_feedback: dict | None = None
) -> ReceivedRatingOut:
    return ReceivedRatingOut(
        track=track,
        sub_feedback=sub_feedback or {},
        session_start=slot.start,
        format=slot.format,
        submitted_at=r.submitted,
        no_show=r.no_show,
        punctuality=r.punctuality,
        engagement=r.engagement,
        preparation=r.preparation,
        performance=r.performance,
        feedback=r.feedback,
    )

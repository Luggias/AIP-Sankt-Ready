"""Rating a session and reading one's ratings (CS 2, package G): FR-13 to FR-16, FR-26, NFR-2,
NFR-4.

The rules are BWL 3's (domain/ratings_blacklist.py); this route only loads, checks and stores.
A rating is written once and never changed or deleted (NFR-4): there is no PUT, PATCH or DELETE,
and tests/api/test_ratings.py checks that. A no-show report gives the other student a point in
the same transaction, dated at the start of the slot (point_from_rating); a suspension that
follows is applied by the tick (FR-29, jobs.suspension_cancellations).
"""

import dataclasses
from collections.abc import Collection, Iterable
from datetime import datetime

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app import repositories
from app.api.setup import active_session
from app.auth import CurrentUser
from app.config import get_settings
from app.db import DbSession, ReleasingRoute, utcnow
from app.models import BookingSetup, CallJoin, Profile, Slot
from app.schemas import (
    CriterionOut,
    CriterionStatOut,
    FocusOut,
    RatingIn,
    RatingOut,
    ReceivedOut,
    ReceivedRatingOut,
    SessionKindOut,
    SubSheetOut,
)
from app.services import accounts, practice_tips, rules
from domain import ratings_blacklist
from domain import types as d

router = APIRouter(tags=["ratings"], route_class=ReleasingRoute)

ALREADY_RATED = "This session has already been rated by this student."
PARTNER_DELETED = "This account was deleted. You can still report a no-show."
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
NO_SHOW_DELAY = ratings_blacklist.NO_SHOW_DELAY  # FR-26: a no-show from 15 min after the start
NO_VIDEO_CALL = (
    "A no-show cannot be reported: the video call in Sankt Ready was not available. You can "
    "still rate the session."
)


# A12 (after #54): a student who got a token for the video call before a no-show could be reported
# cannot be reported. A session ended for both before then has no no-show for either of the two
# (the false no-show of #54): in person or with a link of their own the app cannot see who was
# there, and against the one who ended it the one who stayed away would report the one who came
# (re-review of #62 by CS 2). The one exception: a video call in the app, and only the other one
# got a token for it. Then a report against the one who ended it stays possible, so ending it is
# no way out of a no-show where the app sees who came. Ending early elsewhere to escape a no-show
# is an accepted rest risk (decision CS 2, 07.12.2026; A12 in docs/threat-model.md). Both from
# FR-26's moment, 15 minutes after the start (BWL 3's NO_SHOW_DELAY).
PARTNER_JOINED = (
    "A no-show cannot be reported: your partner joined the video call in Sankt Ready. You can "
    "still rate the session."
)
ENDED_EARLY = (
    "A no-show cannot be reported: the session was ended before a no-show could be reported, "
    "15 minutes after the start. You can still rate the session."
)


def no_show_refusal(
    owner_id: int,
    booker_id: int,
    agreed: Collection[int],
    setup: BookingSetup | None,
    *,
    start: datetime | None = None,
    ended_at: datetime | None = None,
    ended_by: int | None = None,
    joined: Collection[int] = (),
    against: int | None = None,
) -> str | None:
    """FR-26 with the rules above, or None when a report is allowed: both participants agreed to
    the current setup; it was possible to attend it (a video call in the app needs the Zoom keys,
    security review); the session was not ended before a no-show could be reported, unless it is
    the exception above (``ended_by``, set together with ``ended_at``); and the student reported
    (``against``) did not join the video call before then (``joined``, from joined_in_time).
    Without ``against``, whether either of the two can still be reported. The keys are those of
    now, not of the session time (A12 in docs/threat-model.md)."""
    if not {owner_id, booker_id} <= set(agreed):
        return NO_AGREED_SETUP
    if setup is not None and setup.video_call and not get_settings().video_call_enabled:
        return NO_VIDEO_CALL
    reportable = {owner_id, booker_id} if against is None else {against}
    if start is not None and ended_at is not None and ended_at < start + NO_SHOW_DELAY:
        stayed = {owner_id, booker_id} - {ended_by}
        exception = (
            ended_by in (owner_id, booker_id)
            and setup is not None
            and setup.video_call
            and ended_by not in joined
            and stayed <= set(joined)
        )
        reportable &= {ended_by} if exception else set()
        if not reportable:
            return ENDED_EARLY
    if reportable <= set(joined):
        return PARTNER_JOINED
    return None


def no_show_allowed(
    owner_id: int,
    booker_id: int,
    agreed: Collection[int],
    setup: BookingSetup | None,
    **session,
) -> bool:
    """FR-26: whether a no-show report is allowed (no_show_refusal). The route, the overview
    (no_show_from) and the blacklist page (provisional_until) all ask here."""
    return no_show_refusal(owner_id, booker_id, agreed, setup, **session) is None


def joined_in_time(db, sessions: Iterable[tuple[int, datetime]]) -> dict[int, set[int]]:
    """A12: per booking, the students who got a token for its video call before a no-show could
    be reported (``sessions``: booking id and start)."""
    starts = dict(sessions)
    joined: dict[int, set[int]] = {}
    if not starts:
        return joined
    for join in db.scalars(select(CallJoin).where(CallJoin.booking_id.in_(starts))):
        if join.joined_at < starts[join.booking_id] + NO_SHOW_DELAY:
            joined.setdefault(join.booking_id, set()).add(join.student_id)
    return joined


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
    # Locked like the call token (review of #62 by CS 2): a token got just before FR-26's moment
    # but committed after a no-show report would otherwise let that report through.
    booking, slot = active_session(db, booking_id, user.id, lock=True)
    partner = slot.owner_id if user.id == booking.booker_id else booking.booker_id
    # #52 (decision Lukas, 8.12.2026): nobody reads a rating of a deleted account, but a no-show
    # can still be reported; its points stay with the address (app/services/accounts.py)
    if not body.no_show and accounts.is_deleted(db, partner):
        raise HTTPException(status.HTTP_409_CONFLICT, PARTNER_DELETED)
    sub_feedback = {k: p.model_dump(exclude_none=True) for k, p in body.sub_feedback.items()}
    rating = d.Rating(
        booking_id=booking.id,
        rater_id=user.id,
        rated_id=partner,
        submitted=utcnow(),
        # #53, issue #58: the mean of the sheet, never from the request; None for a no-show
        performance=None if body.no_show else ratings_blacklist.performance_of(sub_feedback),
        **body.model_dump(exclude={"track", "sub_feedback"}),  # FR-13: not in BWL 3's type yet
    )
    domain_booking = repositories.to_domain_booking(db, booking, slot)
    existing = repositories.ratings_of_booking(db, booking.id)
    # FR-14: the answer to a second submit, whatever else is wrong. Checked here, not by the
    # wording of validate_rating's message, which BWL 3 may change (review of PR #28 by CS 1).
    if any(r.rater_id == user.id for r in existing):
        raise HTTPException(status.HTTP_409_CONFLICT, ALREADY_RATED)
    errors = rules.rating_errors(
        ratings_blacklist.validate_rating(rating, domain_booking, existing),
        [body.punctuality, body.engagement, body.preparation],
    )
    # FR-13: a track only with at least one criterion, as on the rating page; nothing shows it
    # alone, so a lone track is neither checked nor stored (independent review of #39's fixes).
    # Personal fit has the same criteria for every track: the page asks for none, none is stored.
    track = body.track if body.sub_feedback and slot.format is not d.Format.FIT else None
    rated = db.get(Profile, partner)  # FR-13: the track must be one of the partner's
    errors += rules.sub_feedback_errors(
        body.no_show, track, sub_feedback, rated.tracks if rated else [], slot.format
    )
    setup = db.get(BookingSetup, booking.id)
    # Since issue #29 validate_rating refuses a no-show without a setup both agreed to. The full
    # rule is still checked here as a second line of defence (A12), with what only the app knows
    # (Zoom keys, the early end of #54, joins to the call); the agreement only if validate_rating
    # did not report it already (same constant), so no message comes twice.
    if body.no_show:
        refusal = no_show_refusal(
            slot.owner_id,
            booking.booker_id,
            domain_booking.agreed,
            setup,
            start=slot.start,
            ended_at=booking.ended_at,
            ended_by=booking.ended_by,
            joined=joined_in_time(db, [(booking.id, slot.start)]).get(booking.id, set()),
            against=partner,
        )
        if refusal is not None and refusal not in errors:
            errors.append(refusal)
    if errors:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, " ".join(errors))

    repositories.add_rating(db, rating, track.value if track else None, sub_feedback)
    point = ratings_blacklist.point_from_rating(rating, domain_booking)
    if point is not None:  # FR-26: 2 points for the other student
        # #52: to the new account if the deleted one's address registered again
        owner = accounts.owner_of_points(db, point.student_id)
        repositories.add_point(db, dataclasses.replace(point, student_id=owner))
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
    # #53: only the sheets of the revealed ratings, newest session first like ``rows``
    stats, focus = rules.sheet_summary(
        [sub[r.booking_id][1] for r, _ in rows if r.booking_id in sub]
    )
    return ReceivedOut(
        scores=ratings_blacklist.scores([r for r, _ in rows]),
        ratings=[received_out(r, slot, *sub.get(r.booking_id, (None, {}))) for r, slot in rows],
        criteria=[CriterionStatOut(key=k, mean=mean, count=n) for k, mean, n in stats],
        focus=[
            FocusOut(
                key=k,
                mean=mean,
                count=n,
                comments=c,
                tip=practice_tips.tip(k),
                sessions=[
                    SessionKindOut(format=f, track=t) for f, t in practice_tips.sessions_for(k)
                ],
            )
            for k, mean, n, c in focus
        ],
        # review of #75 by CS 1: the page tells «nothing to work on» from «too little data»
        focus_possible=any(n >= rules.FOCUS_MIN_SCORES for _, _, n in stats),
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

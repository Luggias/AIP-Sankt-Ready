"""Partner search (FR-5, FR-6): students who fit the criteria and have free slots.

The rules are BWL 1's (domain/matching.py, called through app.services.rules with a stand-in
until it is filled in). This module only loads the candidates: free future slots of other
students who are not suspended (FR-29), with their profiles, in one query.

Size [assumption, CS 1, review of PR #8]: the filters are BWL 1's rules and run in Python, so
the query cannot narrow by them. It loads at most MAX_CANDIDATE_SLOTS free slots, the earliest
first. With at most 30 open slots per student that covers about 100 students with full
calendars, well above NFR-7 (50 users); the load test checks the time per search. The format
belongs to the slot (Session 2), so the query already keeps only slots of the searched format;
BWL 1's rules check it again. If HSG-wide use ever needs more, track and language move into the
query too.

Since #49 the track and languages of each slot decide, not those of the profile: BWL 1's
find_partners compares them (#56, PR #65), and to_domain_slot passes them on. A slot from before
#49 (no track, no languages) falls back to the profile, field by field. MAX_CANDIDATE_SLOTS cuts
before that comparison, so many slots of other tracks could push fitting ones out; with 50 users
at 30 open slots each (1500) it does not come to that (review CS 2 of #59).
"""

from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select

from app.api.slots import Clash, card, clashes
from app.auth import CurrentUser
from app.db import DbSession, ReleasingRoute, utcnow
from app.models import Booking, BookingStatus, Profile, Slot
from app.repositories import owners_not_bookable, to_domain_profile, to_domain_slot
from app.schemas import FreeSlotOut, MatchOut, OwnClashOut, SearchIn, SearchOut
from app.services import busy, rate_limit, rules
from domain.matching import Criteria

router = APIRouter(tags=["search"], route_class=ReleasingRoute)

MAX_RESULTS = 50  # students per search; the earliest free slot decides who comes first
MAX_CANDIDATE_SLOTS = 3000


def own_clash(taken: list[Clash], start: datetime, end: datetime) -> OwnClashOut | None:
    """The first of the searcher's times that [start, end) overlaps, as the booking would see it.
    Only a single open own slot can be given up in the booking (``replace_slot_id``)."""
    hits = [c for c in taken if c.start < end and start < c.end]
    if not hits:
        return None
    # A session first: "Your slots" would not show it, its own page does (code review).
    first = next((c for c in hits if c.booking_id is not None), hits[0])
    return OwnClashOut(
        start=first.start,
        end=first.end,
        replace_slot_id=first.slot_id if len(hits) == 1 and first.open else None,
        booking_id=first.booking_id,
    )


@router.get("/search")
def search(query: Annotated[SearchIn, Query()], user: CurrentUser, db: DbSession) -> SearchOut:
    # Before the query: a refused search costs the database nothing (searches_by_student).
    if not rate_limit.searches_by_student.try_hit(str(user.id)):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "Too many searches. Try again in an hour."
        )
    now = utcnow()
    suspended = rules.suspended_students(db, now)
    active = (Booking.slot_id == Slot.id) & (Booking.status == BookingStatus.ACTIVE)
    rows = db.execute(
        select(Slot, Profile)
        .join(Profile, Profile.student_id == Slot.owner_id)
        .outerjoin(Booking, active)
        .where(
            Slot.deleted_at.is_(None),
            Slot.format == query.format,
            Slot.start > now,
            Slot.owner_id != user.id,
            Slot.owner_id.not_in(suspended),
            # #32: slots the searcher could not book for a limit (api/bookings.py)
            Slot.owner_id.not_in(owners_not_bookable(db, user.id, now)),
            Booking.id.is_(None),
        )
        .order_by(Slot.start, Slot.id)
        .limit(MAX_CANDIDATE_SLOTS + 1)
    ).all()
    cut = len(rows) > MAX_CANDIDATE_SLOTS
    rows = rows[:MAX_CANDIDATE_SLOTS]

    criteria = Criteria(
        track=query.track,
        format=query.format,
        languages=frozenset(query.languages),
        programmes=frozenset(query.programmes),
        semester=query.semester,
        gpa=query.gpa,
        tier=query.tier,
        firm=query.firm,
    )
    profiles = {profile.student_id: profile for _, profile in rows}
    slots = {slot.id: slot for slot, _ in rows}
    public = rules.public_scores(db, profiles, now)  # FR-15: ranks by them, shown by the name
    matches = rules.find_partners(
        user.id,
        criteria,
        [to_domain_profile(p) for p in profiles.values()],
        [to_domain_slot(slot, booked=False) for slot, _ in rows],
        suspended,
        now,
        scores={sid: scores for sid, (scores, _) in public.items()},
    )
    # The searcher's own busy times (FR-32, without the entries of their own sessions, FR-38).
    mine = busy.busy_of(db, user.id, now, now + busy.HORIZON)
    # The searcher's own slots and booked sessions, once for all slots (wish CS 2, 10.12.2026):
    # the booking refuses an overlap, so the result says so before the click.
    shown = [s for m in matches[:MAX_RESULTS] for s in m.free_slots]
    taken = (
        clashes(db, user.id, min(s.start for s in shown), max(s.start + s.duration for s in shown))
        if shown
        else []
    )
    return SearchOut(
        matches=[
            MatchOut(
                person=card(
                    profiles[m.profile.student_id], m.scores, public[m.profile.student_id][1]
                ),
                slots=[
                    FreeSlotOut(
                        id=s.slot_id,
                        start=s.start,
                        format=s.format,
                        duration_minutes=s.duration // timedelta(minutes=1),
                        online=s.online,
                        track=slots[s.slot_id].track,
                        languages=slots[s.slot_id].languages,
                        calendar_busy=busy.overlaps(s.start, s.start + s.duration, mine),
                        own_clash=own_clash(taken, s.start, s.start + s.duration),
                    )
                    for s in m.free_slots
                ],
            )
            for m in matches[:MAX_RESULTS]
        ],
        truncated=cut or len(matches) > MAX_RESULTS,
    )

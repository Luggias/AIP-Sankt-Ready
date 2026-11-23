"""Partner search (FR-5, FR-6): students who fit the criteria and have free slots.

The rules are BWL 1's (domain/matching.py, called through app.services.rules with a stand-in
until it is filled in). This module only loads the candidates: free future slots of other
students who are not suspended (FR-29), and their profiles.
"""

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.api.slots import person
from app.auth import CurrentUser
from app.db import DbSession, utcnow
from app.models import Booking, BookingStatus, Profile, Slot
from app.repositories import to_domain_profile, to_domain_slot
from app.schemas import FreeSlotOut, MatchOut, SearchIn
from app.services import rules
from domain.matching import Criteria

router = APIRouter(tags=["search"])

MAX_RESULTS = 50  # students per search; the earliest free slot decides who comes first


@router.get("/search")
def search(query: Annotated[SearchIn, Query()], user: CurrentUser, db: DbSession) -> list[MatchOut]:
    now = utcnow()
    suspended = rules.suspended_students(now)
    active = (Booking.slot_id == Slot.id) & (Booking.status == BookingStatus.ACTIVE)
    slots = db.scalars(
        select(Slot)
        .outerjoin(Booking, active)
        .where(
            Slot.deleted_at.is_(None),
            Slot.start > now,
            Slot.owner_id != user.id,
            Slot.owner_id.not_in(suspended),
            Booking.id.is_(None),
        )
        .order_by(Slot.start)
    ).all()
    owners = {s.owner_id for s in slots}
    profiles = {
        p.student_id: p for p in db.scalars(select(Profile).where(Profile.student_id.in_(owners)))
    }

    matches = rules.find_partners(
        user.id,
        Criteria(**query.model_dump()),
        [to_domain_profile(p) for p in profiles.values()],
        [to_domain_slot(s, booked=False) for s in slots],
        suspended,
        now,
    )
    return [
        MatchOut(
            person=person(profiles[m.profile.student_id]),
            slots=[
                FreeSlotOut(
                    id=s.slot_id,
                    start=s.start,
                    duration_minutes=s.duration // timedelta(minutes=1),
                    online=s.online,
                )
                for s in m.free_slots
            ],
        )
        for m in matches[:MAX_RESULTS]
    ]

"""Suggestion lists for the onboarding and the search: firms and HSG programmes."""

from fastapi import APIRouter

from app.auth import public
from app.db import ReleasingRoute
from app.schemas import FirmOut, ProgrammeOut
from domain.firms import KNOWN_FIRMS, tier_of
from domain.programmes import PROGRAMMES

router = APIRouter(tags=["profile"], route_class=ReleasingRoute)


@router.get("/firms")
@public
def firms() -> list[FirmOut]:
    """Known firms with aliases (for search) and tier (to preview FR-3b in the onboarding)."""
    return [
        FirmOut(name=name, aliases=list(aliases), tier=tier_of(name))
        for name, aliases in sorted(KNOWN_FIRMS.items(), key=lambda item: item[0].casefold())
    ]


@router.get("/programmes")
@public
def programmes() -> list[ProgrammeOut]:
    return [
        ProgrammeOut(label=p.label, abbreviation=p.abbreviation, aliases=list(p.aliases))
        for p in PROGRAMMES
    ]

"""Suggestions for the target-firm field in onboarding and search."""

from fastapi import APIRouter

from app.auth import public
from domain.firms import KNOWN_FIRMS

router = APIRouter(tags=["profile"])


@router.get("/firms")
@public
def firms() -> list[str]:
    return sorted(KNOWN_FIRMS, key=str.casefold)

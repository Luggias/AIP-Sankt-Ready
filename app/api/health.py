"""Liveness and readiness checks (used by Azure Container Apps probes)."""

from fastapi import APIRouter
from sqlalchemy import text

from app.auth import public
from app.db import DbSession, ReleasingRoute

router = APIRouter(tags=["health"], route_class=ReleasingRoute)


@router.get("/health")
@public
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/db")
@public
def health_db(db: DbSession) -> dict[str, str]:
    db.execute(text("SELECT 1"))
    return {"status": "ok"}

"""Internal routes, called by the Azure Container Apps Job, not by browsers."""

import secrets
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, status

from app.auth import public
from app.config import get_settings
from app.db import DbSession, utcnow
from app.services import jobs

router = APIRouter(tags=["internal"], include_in_schema=False)


@router.post("/tick")
@public
def tick(db: DbSession, x_tick_secret: Annotated[str, Header()] = "") -> dict[str, int]:
    # compare_digest takes the same time for every wrong secret (no timing attack).
    if not secrets.compare_digest(x_tick_secret.encode(), get_settings().tick_secret.encode()):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Wrong tick secret.")
    return jobs.delete_expired(db, utcnow())

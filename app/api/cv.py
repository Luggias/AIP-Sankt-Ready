"""CV upload in the first onboarding step (CS 2). FR-19, FR-20, FR-22.

The body is the PDF itself (``Content-Type: application/pdf``), not a multipart form: one file
is all FR-19 allows, and it saves a dependency (python-multipart).
"""

import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from app.auth import public
from app.db import ReleasingRoute
from app.services import rate_limit
from app.services.cv import (
    MAX_CV_BYTES,
    PDF_MAGIC,
    CvExtractor,
    CvTooLong,
    CvUnavailable,
    ProfileSuggestions,
    clean,
    get_cv_extractor,
)

log = logging.getLogger(__name__)
router = APIRouter(tags=["cv"], route_class=ReleasingRoute)
Extractor = Annotated[CvExtractor | None, Depends(get_cv_extractor)]


class CvOut(BaseModel):
    # ok: at least one value; empty: nothing usable in the CV; unavailable: model not reachable
    status: Literal["ok", "empty", "unavailable"]
    suggestions: ProfileSuggestions


async def _read_limited(request: Request) -> bytes:
    """Read the body, but stop as soon as it passes FR-19's limit (no 1 GB upload in memory)."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_CV_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "The CV may be at most 5 MB.")
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_CV_BYTES:
            raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "The CV may be at most 5 MB.")
    return bytes(body)


TOO_MANY = "Too many uploads. Fill in your profile yourself or try again later."


def _count_model_call(ip: str) -> None:
    """Count one model call against all three limits, or against none (review of PR #7 by CS 1):
    a refused upload must not use up the hourly budget of a lecture hall behind one IP. Checking
    and counting happen in one step under the limiters' locks (rate_limit.try_hit_all)."""
    if not rate_limit.try_hit_all(
        (rate_limit.cv_by_ip, ip), (rate_limit.cv_by_ip_day, ip), (rate_limit.cv_total, "all")
    ):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, TOO_MANY)


def _too_many(ip: str) -> bool:
    """Every request counts before its body is read, also those refused later (non-PDF, no key):
    nobody sends 5 MB bodies without end (review of PR #7 by CS 1). The model limits are only an
    early answer here; the binding check for them is _count_model_call before the call."""
    return (
        not rate_limit.cv_requests_by_ip.try_hit(ip)
        or rate_limit.cv_by_ip.blocked(ip)
        or rate_limit.cv_by_ip_day.blocked(ip)
        or rate_limit.cv_total.blocked("all")
    )


@router.post("/cv/suggestions")
@public  # FR-18/19: the CV step comes before the account exists
async def cv_suggestions(request: Request, extractor: Extractor) -> CvOut:
    ip = rate_limit.client_ip(request)
    # The limits in threads, like the call below: cv_total is counted in the database, which can
    # wait up to 5 s for a connection, and in the event loop every request waited with it (third
    # review of PR #35 by CS 2).
    if await run_in_threadpool(_too_many, ip):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, TOO_MANY)

    pdf = await _read_limited(request)
    # PDF readers accept the header within the first 1024 bytes (own /code-review of PR #7).
    if PDF_MAGIC not in pdf[:1024]:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Upload your CV as a PDF.")

    empty = ProfileSuggestions()
    if extractor is None:
        return CvOut(status="unavailable", suggestions=empty)

    # Check and count in one step, right before the call that costs money: uploads sent at the
    # same moment cannot all pass a separate check (regression test: simultaneous uploads).
    await run_in_threadpool(_count_model_call, ip)
    try:
        # The SDK call blocks; a thread keeps the event loop free for other students.
        raw = await run_in_threadpool(extractor.extract, pdf)
    except CvTooLong as error:
        log.info("CV refused: %s", error)
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE,
            "Your CV is too long to read. Upload a shorter version (1-3 pages) or fill in "
            "yourself.",
        ) from None
    except CvUnavailable as error:
        log.warning("CV suggestions unavailable: %s", error)
        return CvOut(status="unavailable", suggestions=empty)  # FR-22: fill in by hand

    suggestions = clean(raw)
    return CvOut(status="empty" if suggestions.is_empty() else "ok", suggestions=suggestions)

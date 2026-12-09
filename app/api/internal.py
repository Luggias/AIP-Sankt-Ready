"""Internal routes, called by the Azure Container Apps Job, not by browsers."""

import logging
import secrets
from collections.abc import Callable
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.auth import public
from app.config import get_settings
from app.db import DbSession, ReleasingRoute, utcnow
from app.services import accounts, jobs, mail_blocks, rules, session_files
from app.services.email import EmailSender, get_email_sender
from app.services.mail_blocks import BrevoBlocklist, get_blocklist

log = logging.getLogger(__name__)
router = APIRouter(tags=["internal"], include_in_schema=False, route_class=ReleasingRoute)


def _guarded(job: Callable[..., dict[str, int]], db: Session, *args) -> dict[str, int]:
    """One job of the tick: an error is logged and the jobs after it still run (second review of
    PR #35 by CS 2: one mail that could not be built stopped the whole tick, every 10 minutes).
    The answer names the job that failed."""
    try:
        return job(db, *args)
    except Exception:
        db.rollback()
        log.exception("Tick job %s failed", job.__name__)
        return {f"{job.__name__}_failed": 1}


def _suspensions(db: Session, now: datetime) -> dict[int, datetime] | None:
    """rules.suspensions for the jobs below; None if it failed, then each job reads them itself,
    guarded (fourth review of PR #35 by CS 2: outside _guarded, one error stopped the jobs after
    it, the calendars too)."""
    try:
        return rules.suspensions(db, now)
    except Exception:
        db.rollback()
        log.exception("Reading the suspensions failed")
        return None


@router.post("/tick")
@public
def tick(
    db: DbSession,
    mailer: Annotated[EmailSender, Depends(get_email_sender)],
    blocklist: Annotated[BrevoBlocklist | None, Depends(get_blocklist)],
    x_tick_secret: Annotated[str, Header()] = "",
) -> dict[str, int]:
    # compare_digest takes the same time for every wrong secret (no timing attack).
    if not secrets.compare_digest(x_tick_secret.encode(), get_settings().tick_secret.encode()):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Wrong tick secret.")
    now = utcnow()
    counts = _guarded(jobs.delete_expired, db, now)
    counts |= _guarded(session_files.delete_old, db, now)  # #55: 7 days after the session
    counts |= _guarded(accounts.drop_kept, db, now)  # #52: the address once no point counts
    counts |= _guarded(jobs.setup_deadlines, db, now, mailer)
    # Computed once for both jobs (review of PR #28 by CS 1); neither of them adds points.
    until = _suspensions(db, now)
    # In this order: the deadlines of FR-12 and the cancellations of FR-29 must not wait for slow
    # calendars (review of PR #14).
    return (
        counts
        | _guarded(jobs.suspension_cancellations, db, now, mailer, until)  # FR-29
        | _guarded(jobs.suspension_lifted, db, now, mailer, until)  # FR-27
        # FR-9: after FR-12 and FR-29, so a session they cancel now gets no reminder; before the
        # calendars, so reminders do not wait for slow ones (code review of package H)
        | _guarded(jobs.session_reminders, db, now, mailer, until)
        | _guarded(jobs.sync_calendars, db, now)
        # after the calendars were read: only those still not readable (package H)
        | _guarded(jobs.calendar_failing_mails, db, now, mailer)
        # last: nothing waits for it; who unsubscribed through Brevo's link (mail_blocks.py)
        | _guarded(mail_blocks.sync_mail_blocks, db, now, blocklist)
    )

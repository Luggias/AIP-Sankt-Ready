"""Internal routes, called by the Azure Container Apps Job, not by browsers."""

import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, status

from app.auth import public
from app.config import get_settings
from app.db import DbSession, utcnow
from app.services import jobs, rules
from app.services.email import EmailSender, get_email_sender

router = APIRouter(tags=["internal"], include_in_schema=False)


@router.post("/tick")
@public
def tick(
    db: DbSession,
    mailer: Annotated[EmailSender, Depends(get_email_sender)],
    x_tick_secret: Annotated[str, Header()] = "",
) -> dict[str, int]:
    # compare_digest takes the same time for every wrong secret (no timing attack).
    if not secrets.compare_digest(x_tick_secret.encode(), get_settings().tick_secret.encode()):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Wrong tick secret.")
    now = utcnow()
    counts = jobs.delete_expired(db, now) | jobs.setup_deadlines(db, now, mailer)
    # Computed once for both jobs (review of PR #28 by CS 1); neither of them adds points.
    until = rules.suspensions(db, now)
    # In this order: the deadlines of FR-12 and the cancellations of FR-29 must not wait for slow
    # calendars (review of PR #14).
    return (
        counts
        | jobs.suspension_cancellations(db, now, mailer, until)  # FR-29
        | jobs.suspension_lifted(db, now, mailer, until)  # FR-27
        # FR-9: after FR-12 and FR-29, so a session they cancel now gets no reminder; before the
        # calendars, so reminders do not wait for slow ones (code review of package H)
        | jobs.session_reminders(db, now, mailer, until)
        | jobs.sync_calendars(db, now)
        # after the calendars were read: only those still not readable (package H)
        | jobs.calendar_failing_mails(db, now, mailer)
    )

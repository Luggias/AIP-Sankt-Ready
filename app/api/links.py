"""Short links for posters and screens, with a count per day (wish CS 1, 10.12.2026).

The QR code on the HSG info screens points to /s/screen. The app adds one to the count of the day
and sends the visitor on to the start page. Only the number is stored: no address, no cookie, no
time of day (privacy policy, «Technical data»). A count of visits, not of people: whoever scans
twice counts twice. Reading the numbers: runbook, «Betrieb».
"""

import logging

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth import public
from app.db import DbSession, ReleasingRoute, utcnow
from app.models import LinkVisit
from domain.zones import ZURICH

log = logging.getLogger(__name__)
router = APIRouter(tags=["links"], include_in_schema=False, route_class=ReleasingRoute)

# Only these are counted, so nobody can fill the table with names of their own.
SOURCES = {
    "screen",  # QR code on the HSG info screens (December 2026)
}


def _count(db: Session, source: str) -> None:
    """One more visit today (in St. Gallen); one row per source and day, so the table cannot grow
    faster than that, however often someone calls the link."""
    insert = postgresql.insert if db.get_bind().dialect.name == "postgresql" else sqlite.insert
    row = insert(LinkVisit).values(source=source, day=utcnow().astimezone(ZURICH).date(), n=1)
    db.execute(
        row.on_conflict_do_update(
            index_elements=[LinkVisit.source, LinkVisit.day], set_={"n": LinkVisit.n + 1}
        )
    )
    db.commit()


# HEAD as well, like the frontend: link scanners check with HEAD first. Only GET counts.
@router.api_route("/s/{source}", methods=["GET", "HEAD"])
@public  # a poster has no login; the answer is only the redirect
def short_link(source: str, request: Request, db: DbSession) -> RedirectResponse:
    if request.method == "GET" and source in SOURCES:
        try:
            _count(db, source)
        except SQLAlchemyError:  # the visitor still gets to the page
            db.rollback()
            log.exception("Counting the visit of /s/%s failed", source)
    # 302 and no-store: a browser must ask again next time, or a second scan would not count.
    return RedirectResponse("/", status_code=302, headers={"Cache-Control": "no-store"})

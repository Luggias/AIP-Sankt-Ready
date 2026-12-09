"""Brevo's block list for transactional mail (CS 1, 9.12.2026; runbook, NFR-5, «Abmelden-Link»).

Brevo adds a ``List-Unsubscribe`` header with its own link to every mail; below the Enterprise
plan it cannot be turned off. One click on «Unsubscribe» in Outlook or Gmail puts the address on
Brevo's block list, and from then on Brevo drops every mail of the app to it, bookings and
calendar invitations too («Blocked» in its log), while ``BrevoSender.send`` still gets 201. So the
tick copies the list onto the accounts (``sync_mail_blocks``), the overview tells the student, and
the student can ask for the mails again (``DELETE /api/me/mail-block``), for their own address
only.

Only the time of the block is stored, on the account; addresses on the list without an account
are not kept. Every reason counts (unsubscribed, marked as spam, hard bounce, blocked in Brevo's
account): the student who can log in wants the mails of their sessions, whatever put the address
there.

Only with ``MAIL_BACKEND=brevo`` (``make_blocklist``); locally and in the CI nothing is asked.
"""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from urllib.parse import quote

import httpx
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.models import User

log = logging.getLogger(__name__)

API = "https://api.brevo.com/v3/smtp/blockedContacts"
PAGE = 100  # the most Brevo returns at once
MAX_PAGES = 50  # 5000 blocked addresses; far more than the course has students


@dataclass(frozen=True)
class BrevoBlocklist:
    api_key: str
    transport: httpx.BaseTransport | None = None  # tests answer in place of Brevo

    def _client(self) -> httpx.Client:
        headers = {"api-key": self.api_key, "accept": "application/json"}
        return httpx.Client(headers=headers, timeout=10, transport=self.transport)

    def blocked(self) -> dict[str, datetime | None]:
        """Every address on the list, in lower case, with when it was blocked (None if Brevo's
        time cannot be read). Without startDate and endDate, for which the reference names no
        default range (runbook: checked after the deploy); oldest first, so a block added while
        reading only adds to the end instead of shifting a page that was read already."""
        found: dict[str, datetime | None] = {}
        with self._client() as client:
            for page in range(MAX_PAGES):
                params = {"limit": PAGE, "offset": page * PAGE, "sort": "asc"}
                response = client.get(API, params=params)
                _check(response)
                contacts = response.json().get("contacts") or []
                for contact in contacts:
                    found[contact["email"].strip().lower()] = _time(contact.get("blockedAt"))
                if len(contacts) < PAGE:
                    return found
        # Not a partial list: ``sync_mail_blocks`` would lift the blocks of everyone beyond it.
        raise RuntimeError(f"Brevo's block list has more than {PAGE * MAX_PAGES} addresses")

    def unblock(self, email: str) -> None:
        """Take the address off the list; 404 means it is not on it (any more), which is fine."""
        with self._client() as client:
            response = client.delete(f"{API}/{quote(email, safe='')}")
        if response.status_code != 404:
            _check(response)


def _check(response: httpx.Response) -> None:
    if response.is_error:
        # Brevo says why (wrong key, bad parameter); the key is not in the answer.
        log.error("Brevo answered %s: %s", response.status_code, response.text[:500])
    response.raise_for_status()


def _time(value: object) -> datetime | None:
    """Brevo's ``blockedAt``, e.g. "2017-05-01T12:30:00Z", as aware UTC."""
    try:
        parsed = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


def make_blocklist(settings: Settings) -> BrevoBlocklist | None:
    """Brevo's list only where Brevo sends the mails; None does nothing (locally, CI)."""
    if settings.mail_backend == "brevo":
        return BrevoBlocklist(settings.brevo_api_key)
    return None


@lru_cache
def get_blocklist() -> BrevoBlocklist | None:
    """FastAPI dependency; tests override it (tests/api/conftest.py)."""
    return make_blocklist(get_settings())


def sync_mail_blocks(
    db: Session, now: datetime, blocklist: BrevoBlocklist | None
) -> dict[str, int]:
    """Job of the tick: ``User.mail_blocked_at`` as on Brevo's list. Set for an account whose
    address is on it, cleared once it is off (lifted by the student or in Brevo's account).

    Brevo is asked first, while the session holds no connection. A student who lifts the block
    between the request and the commit below gets the notice back until the next tick, which
    finds the address off the list; lifting again is harmless (404). If Brevo cannot be reached,
    the job fails (``_guarded`` logs it) and every account keeps what it had."""
    if blocklist is None:
        return {}
    blocked = blocklist.blocked()
    users = db.scalars(
        select(User).where(or_(User.mail_blocked_at.is_not(None), User.email.in_(list(blocked))))
    ).all()
    counts = {"mail_blocked": 0, "mail_unblocked": 0}
    for user in users:
        if user.email not in blocked:
            user.mail_blocked_at = None
            counts["mail_unblocked"] += 1
            continue
        since = blocked[user.email]
        # blocked again after a lift: Brevo's newer time; a time Brevo did not give stays as it is
        if user.mail_blocked_at is None or (since is not None and since != user.mail_blocked_at):
            user.mail_blocked_at = since or now
            counts["mail_blocked"] += 1
    db.commit()
    return counts

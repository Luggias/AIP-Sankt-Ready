"""NFR-8: e-mails arrive within 2 minutes. System test against a live app (protocol in
docs/reviews/, steps in the runbook, «Lasttest und Mail-Zeiten»).

Triggers real mails through the API and measures, per mail, the time from the request until
- Brevo accepted it (event `requests`): the app handed it over, and
- the recipient's mail server accepted it (event `delivered`): what NFR-8 is judged by.
The times come from Brevo's event log (API key from BREVO_API_KEY in your .env, never printed).

Flows:
- `reset`: a password-reset mail to the first account (FR-24).
- `booking`: the second account books a slot of the first one 30 days ahead (FR-8, with #14 the
  invitation), then cancels it early, without a point (FR-10), and the slot is deleted again.
  Measures the booking mails to both and the cancellation mail.

Mails triggered by the tick job (FR-12 reminder and cancellation, FR-29) go out up to 10 minutes
late by design (one tick every 10 minutes) and are not measured here.

    export NFR8_ACCOUNTS="first.last+lt1@student.unisg.ch,first.last+lt2@student.unisg.ch"
    read -s "LOAD_PASSWORD?Password of the test accounts: "; export LOAD_PASSWORD   # zsh
    PYTHONPATH=. uv run python tests/manual/nfr8_mail_latency.py \\
        https://sanktready.ch booking --rounds 3

Locally (`--mailpit`) it reads Mailpit instead of Brevo, to try the flows without sending mail.
Addresses are shown as A and B only. Exit code 1 if a mail is not delivered within 2 minutes.
"""

import argparse
import os
import sys
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import httpx

LIMIT = timedelta(minutes=2)  # NFR-8
BREVO_EVENTS = "https://api.brevo.com/v3/smtp/statistics/events"
MAILPIT = "http://localhost:8025/api/v1/messages"


@dataclass
class Result:
    flow: str
    to: str  # "A" or "B"
    accepted: timedelta | None  # Brevo accepted (Mailpit: received)
    delivered: timedelta | None  # the recipient's server accepted


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("base_url", help="e.g. https://sanktready.ch")
    parser.add_argument("flow", choices=["reset", "booking"])
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--mailpit", action="store_true", help="read Mailpit instead of Brevo")
    parser.add_argument(
        "--wait", type=int, default=300, help="seconds to look for a mail before calling it lost"
    )
    return parser.parse_args()


def accounts() -> tuple[list[str], str]:
    emails = [a.strip() for a in os.environ.get("NFR8_ACCOUNTS", "").split(",") if a.strip()]
    password = os.environ.get("LOAD_PASSWORD", "")
    if len(emails) < 2 or not password:
        sys.exit("Set NFR8_ACCOUNTS (two addresses) and LOAD_PASSWORD (see the top of this file).")
    return emails[:2], password


class Mailbox:
    """When mails to an address were accepted and delivered, from Brevo or Mailpit."""

    def __init__(self, mailpit: bool) -> None:
        self.mailpit = mailpit
        if not mailpit:
            from app.config import get_settings  # reads the key from .env

            self.key = get_settings().brevo_api_key
            if not self.key:
                sys.exit("BREVO_API_KEY is missing in .env.")

    def messages(self, address: str) -> dict[str, dict[str, datetime]]:
        """The mails to ``address`` of the last day: per message, when it was accepted
        ("requests") and delivered ("delivered")."""
        found: dict[str, dict[str, datetime]] = {}
        if self.mailpit:
            response = httpx.get(MAILPIT, params={"limit": 200}, timeout=10)
            for message in response.json()["messages"]:
                if address.lower() in {t["Address"].lower() for t in message["To"]}:
                    created = datetime.fromisoformat(message["Created"].replace("Z", "+00:00"))
                    found[message["ID"]] = {"requests": created, "delivered": created}
            return found
        response = httpx.get(
            BREVO_EVENTS,
            params={"email": address, "days": 1, "limit": 100, "sort": "desc"},
            headers={"api-key": self.key, "accept": "application/json"},
            timeout=10,
        )
        response.raise_for_status()
        for event in response.json().get("events", []):
            if event["event"] in ("requests", "delivered"):
                found.setdefault(event["messageId"], {})[event["event"]] = datetime.fromisoformat(
                    event["date"]
                )
        return found


def measure(
    box: Mailbox,
    flow: str,
    label: str,
    address: str,
    sent: datetime,
    known: set[str],
    wait: timedelta,
) -> Result:
    """The first mail to ``address`` that was not there before the request (``known``): matching
    by time alone would count a mail of the previous flow, since the clocks may differ."""
    accepted = delivered = None
    while datetime.now(UTC) - sent < wait:
        new = [times for key, times in box.messages(address).items() if key not in known]
        if new:
            first = min(new, key=lambda t: t.get("requests") or t.get("delivered"))
            accepted, delivered = first.get("requests"), first.get("delivered")
            if delivered:
                break
        time.sleep(5)
    return Result(
        flow,
        label,
        accepted - sent if accepted else None,
        delivered - sent if delivered else None,
    )


def login(base: str, email: str, password: str) -> httpx.Client:
    client = httpx.Client(base_url=base, timeout=20)
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    if response.status_code != 200:
        sys.exit(f"Login failed ({response.status_code}). Check the accounts and the password.")
    return client


def reset(base: str, box: Mailbox, a: str, wait: timedelta) -> list[Result]:
    known = set(box.messages(a))
    sent = datetime.now(UTC)
    response = httpx.post(f"{base}/api/auth/password-reset", json={"email": a}, timeout=20)
    if response.status_code != 202:
        sys.exit(f"Password reset answered {response.status_code} (limit: 3 per hour).")
    return [measure(box, "reset", "A", a, sent, known, wait)]


def booking(
    base: str, box: Mailbox, a: str, b: str, password: str, wait: timedelta
) -> list[Result]:
    owner, booker = login(base, a, password), login(base, b, password)
    day = datetime.now(UTC).date() + timedelta(days=30)
    start = datetime(day.year, day.month, day.day, 9, 0, tzinfo=UTC)
    slot = owner.post(
        "/api/slots",
        json={
            "start": start.isoformat(),
            "format": "personal_fit",
            "duration_minutes": 30,
            "online": True,
        },
    )
    if slot.status_code != 201:
        sys.exit(f"Publishing the test slot answered {slot.status_code}: {slot.text}")
    slot_id = slot.json()["id"]
    try:
        known_a, known_b = set(box.messages(a)), set(box.messages(b))
        sent = datetime.now(UTC)
        booked = booker.post("/api/bookings", json={"slot_id": slot_id})
        if booked.status_code != 201:
            sys.exit(f"Booking answered {booked.status_code}: {booked.text}")
        results = [
            measure(box, "booking", "A", a, sent, known_a, wait),
            measure(box, "booking", "B", b, sent, known_b, wait),
        ]
        known_a = set(box.messages(a))
        sent = datetime.now(UTC)
        cancelled = booker.post(f"/api/bookings/{booked.json()['id']}/cancel")
        if cancelled.status_code != 200 or cancelled.json()["points"] != 0:
            sys.exit(f"Cancelling answered {cancelled.status_code}: {cancelled.text}")
        results.append(measure(box, "cancel", "A", a, sent, known_a, wait))
        return results
    finally:
        owner.delete(f"/api/slots/{slot_id}")  # free again after the booker cancelled


def seconds(value: timedelta | None) -> str:
    return f"{value.total_seconds():6.1f} s" if value is not None else "   not found"


def main() -> None:
    args = parse_args()
    (a, b), password = accounts()
    box = Mailbox(args.mailpit)
    base = args.base_url.rstrip("/")
    results: list[Result] = []
    for round_ in range(1, args.rounds + 1):
        wait = timedelta(seconds=args.wait)
        if args.flow == "reset":
            found = reset(base, box, a, wait)
        else:
            found = booking(base, box, a, b, password, wait)
        for r in found:
            print(
                f"round {round_}  {r.flow:8} to {r.to}  accepted {seconds(r.accepted)}  "
                f"delivered {seconds(r.delivered)}"
            )
        results += found
    late = [r for r in results if r.delivered is None or r.delivered > LIMIT]
    worst = max((r.delivered for r in results if r.delivered), default=None)
    print(
        f"NFR-8: {len(results)} mails, slowest delivered after {seconds(worst).strip()}, "
        f"{'passed' if not late else f'FAILED ({len(late)} late or lost)'} (limit 2 minutes)"
    )
    sys.exit(1 if late else 0)


if __name__ == "__main__":
    main()

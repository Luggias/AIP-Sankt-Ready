"""NFR-7: load test with Locust. 50 students use the app at the same time; p95 under 2 seconds.

Not part of the test suite: it runs against a live app (protocol in docs/reviews/, steps in the
runbook, «Lasttest und Mail-Zeiten»). Each simulated student logs in once, then moves through the
pages a student uses most, with 1 to 5 seconds between clicks: overview, search, own slots, own
profile, the landing page. With LOAD_WRITES=1 they also publish a slot far ahead and delete it
again (no e-mail is sent for that).

No mails, no CV upload: mails would go to the test accounts' real inboxes and count against the
Brevo limit, and every CV costs money at Bedrock. Booking under load is NFR-3's test
(tests/db/test_nfr3_concurrency.py).

Accounts: a few real test accounts, e.g. with plus addressing (`first.last+lt1@student.unisg.ch`),
created through the normal onboarding. Several simulated students share one account, each with
its own login session. Nothing is printed about them.

    export LOAD_ACCOUNTS="first.last+lt1@student.unisg.ch,first.last+lt2@student.unisg.ch"
    read -s "LOAD_PASSWORD?Password of the test accounts: "; export LOAD_PASSWORD   # zsh
    uvx --from locust==2.47.0 locust -f tests/manual/nfr7_load.py --host https://sanktready.ch \\
        --headless -u 50 -r 5 -t 5m --csv nfr7 --html nfr7.html

Exit code 1 if the 95th percentile of all requests is 2 seconds or more, or more than 1 % fail.
"""

import itertools
import os
import random
from datetime import UTC, datetime, timedelta

from locust import HttpUser, between, events, task
from locust.exception import StopUser

ACCOUNTS = [a.strip() for a in os.environ.get("LOAD_ACCOUNTS", "").split(",") if a.strip()]
PASSWORD = os.environ.get("LOAD_PASSWORD", "")
WRITES = os.environ.get("LOAD_WRITES") == "1"
P95_LIMIT_MS = 2000  # NFR-7
MAX_FAILURE_RATIO = 0.01

_accounts = itertools.cycle(ACCOUNTS or [""])

# Searches students would type: track, format of the slots, at least one language (FR-5).
SEARCHES = [
    {"track": "consulting", "format": "case_study", "languages": "de"},
    {"track": "consulting", "format": "personal_fit", "languages": ["de", "en"]},
    {"track": "investment_banking", "format": "technical", "languages": "en"},
    {"track": "private_equity", "format": "technical", "languages": "en"},
    {"track": "law", "format": "personal_fit", "languages": "de"},
]


@events.init_command_line_parser.add_listener
def _check_setup(parser, **kwargs):
    if not ACCOUNTS or not PASSWORD:
        raise SystemExit("Set LOAD_ACCOUNTS and LOAD_PASSWORD (see the top of this file).")


class Student(HttpUser):
    wait_time = between(1, 5)  # think time between two clicks

    def on_start(self) -> None:
        email = next(_accounts)
        response = self.client.post(
            "/api/auth/login", json={"email": email, "password": PASSWORD}, name="/api/auth/login"
        )
        if response.status_code != 200:
            raise StopUser()  # a wrong password must not turn into 50 failed logins a second

    @task(4)
    def overview(self) -> None:
        self.client.get("/api/overview")

    @task(4)
    def search(self) -> None:
        self.client.get("/api/search", params=random.choice(SEARCHES), name="/api/search")

    @task(2)
    def own_slots(self) -> None:
        self.client.get("/api/slots/mine")

    @task(2)
    def me(self) -> None:
        self.client.get("/api/me")

    @task(1)
    def landing_page(self) -> None:
        self.client.get("/", name="/ (frontend)")

    @task(1)
    def publish_and_delete(self) -> None:
        if not WRITES:
            return
        # Far ahead and at a random quarter hour, so simulated students on the same account
        # rarely pick overlapping times; an overlap (409) is a correct answer, not a failure.
        day = datetime.now(UTC).date() + timedelta(days=random.randint(20, 85))
        start = datetime(
            day.year,
            day.month,
            day.day,
            random.randint(7, 17),
            15 * random.randint(0, 3),
            tzinfo=UTC,
        )
        body = {
            "start": start.isoformat(),
            "format": "personal_fit",
            "duration_minutes": 30,
            "online": True,
        }
        with self.client.post("/api/slots", json=body, catch_response=True) as response:
            if response.status_code == 409:
                response.success()
                return
            if response.status_code != 201:
                return
            slot_id = response.json()["id"]
        self.client.delete(f"/api/slots/{slot_id}", name="/api/slots/[id]")


@events.quitting.add_listener
def _verdict(environment, **kwargs) -> None:
    total = environment.stats.total
    if total.num_requests == 0:
        environment.process_exit_code = 1
        return
    p95 = total.get_response_time_percentile(0.95)
    failures = total.num_failures / total.num_requests
    passed = p95 < P95_LIMIT_MS and failures <= MAX_FAILURE_RATIO
    print(
        f"NFR-7: {total.num_requests} requests, p95 {p95:.0f} ms, failures {failures:.2%}, "
        f"{'passed' if passed else 'FAILED'} (limit p95 < {P95_LIMIT_MS} ms)"
    )
    environment.process_exit_code = 0 if passed else 1

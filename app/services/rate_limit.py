"""In-memory rate limits for login and e-mails (threat model of CS 2).

Two facts shape the limits (review of package B):

* **Real client IP.** On Azure every request arrives from the Container Apps ingress. The
  student's address is the last entry the ingress appends to ``X-Forwarded-For``; see
  ``client_ip``. Entries further left are written by the client and can be faked.
* **Many students share one IP.** In the HSG Wi-Fi a whole lecture hall leaves through the same
  public address. Limits per IP are therefore generous and only stop a single machine that
  tries hundreds of addresses. Limits that lock a person out are keyed by address **and** IP,
  so a stranger cannot lock someone else's account.

Kept in the process, which is why the Container App runs with **at most one replica**
(maxReplicas 1, review of PR #4 by CS 2): with two, each would count on its own, the login limits
would double and the daily mail budget would become 560, above Brevo's 300.

Known limit: with minReplicas 0 the container stops after a quiet phase and the counters start
from zero. Someone guessing slowly, with pauses longer than the scale-down, is not stopped by
these limits; argon2 keeps each guess slow, and the 10 mails per address and day still hold
within one container's life. If that is not enough: move the counters to Postgres.
"""

import threading
import time
from collections import deque

from fastapi import Request

from app.config import get_settings


class RateLimiter:
    def __init__(self, limit: int, window_seconds: float) -> None:
        self.limit = limit
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._calls = 0

    def _prune(self, key: str, now: float) -> deque[float] | None:
        hits = self._hits.get(key)
        if hits is None:
            return None
        while hits and hits[0] <= now - self.window:
            hits.popleft()
        if not hits:
            del self._hits[key]  # no memory for keys that are quiet again
            return None
        return hits

    def _sweep(self, now: float) -> None:
        """Every 1000 calls, forget every key whose window has passed."""
        self._calls += 1
        if self._calls % 1000 == 0:
            for key in list(self._hits):
                self._prune(key, now)

    def blocked(self, key: str) -> bool:
        with self._lock:
            hits = self._prune(key, time.monotonic())
            return hits is not None and len(hits) >= self.limit

    def hit(self, key: str) -> None:
        with self._lock:
            now = time.monotonic()
            self._sweep(now)
            hits = self._prune(key, now)
            if hits is None:
                hits = self._hits[key] = deque()
            hits.append(now)

    def try_hit(self, key: str) -> bool:
        """Check and count in one step under the lock: False if the limit is reached, else the
        hit is counted. For costly calls, where ``blocked`` then ``hit`` would let requests that
        arrive together all pass the check before any of them is counted."""
        return try_hit_all((self, key))

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._hits.clear()
            else:
                self._hits.pop(key, None)

    def __len__(self) -> int:
        return len(self._hits)


def try_hit_all(*checks: tuple[RateLimiter, str] | tuple[RateLimiter, str, int]) -> bool:
    """Like ``try_hit`` for several limits at once, all or nothing: if one is reached, none is
    counted (review of PR #13). Chained ``try_hit`` calls would count the earlier limits for a
    request that a later one refuses. The locks are taken in a fixed order, so two calls with
    the same limiters cannot wait for each other. A third value counts the hit that many times
    (session_mail.py: a mail that pays its removal ahead)."""
    weights: dict[tuple[int, str], int] = {}
    by_id = {}
    for limiter, key, *weight in checks:
        by_id[id(limiter)] = limiter
        weights[id(limiter), key] = weights.get((id(limiter), key), 0) + (weight or [1])[0]
    limiters = sorted(by_id.values(), key=id)
    for limiter in limiters:
        limiter._lock.acquire()
    try:
        now = time.monotonic()
        for (limiter_id, key), weight in weights.items():
            limiter = by_id[limiter_id]
            hits = limiter._prune(key, now)
            if len(hits or ()) + weight > limiter.limit:
                return False
        for (limiter_id, key), weight in weights.items():
            limiter = by_id[limiter_id]
            limiter._sweep(now)
            hits = limiter._prune(key, now)
            if hits is None:
                hits = limiter._hits[key] = deque()
            hits.extend([now] * weight)
        return True
    finally:
        for limiter in reversed(limiters):
            limiter._lock.release()


def client_ip(request: Request) -> str:
    """The student's IP. Behind ``TRUSTED_PROXY_HOPS`` proxies (1 on Azure), it is the entry
    that the nearest trusted proxy appended to X-Forwarded-For, i.e. counted from the right."""
    hops = get_settings().trusted_proxy_hops
    forwarded = request.headers.get("x-forwarded-for")
    if hops > 0 and forwarded:
        entries = [entry.strip() for entry in forwarded.split(",") if entry.strip()]
        if entries:
            return entries[-hops] if len(entries) >= hops else entries[0]
    return request.client.host if request.client else "unknown"


MINUTE, HOUR, DAY = 60, 60 * 60, 24 * 60 * 60

# Login: wrong passwords.
login_by_account_and_ip = RateLimiter(5, 15 * MINUTE)  # locks only the guessing machine
login_by_account = RateLimiter(50, 15 * MINUTE)  # brakes guessing from many machines
login_by_ip = RateLimiter(100, 15 * MINUTE)  # one machine trying many addresses

# Confirmation: wrong passwords per link. After 5, the link is deleted (app/api/auth.py).
confirm_by_link = RateLimiter(5, DAY)

# E-mails (confirmation, hint, reset).
mails_by_account_and_ip = RateLimiter(3, HOUR)  # the student's own repeats: answer 429
mails_by_account = RateLimiter(10, DAY)  # protects an inbox: further requests send nothing
mails_by_ip = RateLimiter(100, HOUR)
mails_total = RateLimiter(280, DAY)  # Brevo free plan: 300 mails per day
# FR-9 reminders count towards mails_total too, but take at most this share of it, so sign-up
# and reset mails keep room (security review of package H); and at most 3 sessions (6 mails) per
# pair of students a day, so a few accounts that book each other cannot use up the share of
# everyone else (second round). Per pair, not per student: otherwise someone who books another
# student's slots again and again would use up that student's reminders for sessions with
# others (automated security review). Over a limit, the next tick tries again.
reminder_mails_total = RateLimiter(100, DAY)
reminder_mails_by_pair = RateLimiter(6, DAY)
# And at most 5 sessions (10 mails) a day per booker, who causes them (second automated security
# review): otherwise one account that books the slots of many different students would get
# around the pair limit. Keyed on the booker only, so nobody can use up someone else's share.
reminder_mails_by_booker = RateLimiter(10, DAY)

# CV upload: every call costs money at the LLM provider (CS 2, FR-19).
cv_requests_by_ip = RateLimiter(150, HOUR)  # every request, before the body is read (review #7)
# A lecture hall on HSG Wi-Fi shares one IP: room for 30 students who retry once or twice
# (own /code-review of #7; 10 locked out the demo). The bill is capped by cv_total.
cv_by_ip = RateLimiter(60, HOUR)
# One IP must not use up the shared budget (automated security review of #7): a lecture hall
# gets 80 a day, so at least 3 IPs are needed to exhaust cv_total.
cv_by_ip_day = RateLimiter(80, DAY)
cv_total = RateLimiter(200, DAY)  # caps the daily bill whatever happens (50 users, NFR-7)

# Cancellation mails (FR-10). Cancelling early costs nothing, so booking and cancelling again and
# again could flood an inbox. Own counters, not mails_by_account: otherwise someone could use up
# another student's limit and block their reset mails (review of FR-10).
cancel_mails_by_recipient = RateLimiter(5, DAY)
cancel_mails_by_sender = RateLimiter(10, DAY)

ALL = [
    confirm_by_link,
    cv_requests_by_ip,
    cv_by_ip,
    cv_by_ip_day,
    cv_total,
    login_by_account_and_ip,
    login_by_account,
    login_by_ip,
    mails_by_account_and_ip,
    mails_by_account,
    mails_by_ip,
    mails_total,
    reminder_mails_total,
    reminder_mails_by_pair,
    reminder_mails_by_booker,
    cancel_mails_by_recipient,
    cancel_mails_by_sender,
]

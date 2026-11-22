"""Small in-memory rate limiter for login and e-mail sending (threat model of CS 2).

Kept in the process: with one replica on Azure (minReplicas 0-1) that is enough. With several
replicas each one counts on its own, so the effective limit grows; then move it to Postgres.
"""

import threading
import time
from collections import defaultdict, deque


class RateLimiter:
    def __init__(self, limit: int, window_seconds: float) -> None:
        self.limit = limit
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> deque[float]:
        hits = self._hits[key]
        while hits and hits[0] <= now - self.window:
            hits.popleft()
        return hits

    def blocked(self, key: str) -> bool:
        with self._lock:
            return len(self._prune(key, time.monotonic())) >= self.limit

    def hit(self, key: str) -> None:
        with self._lock:
            now = time.monotonic()
            self._prune(key, now).append(now)

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._hits.clear()
            else:
                self._hits.pop(key, None)


# 5 wrong passwords per address and 30 per IP within 15 minutes.
login_failures_by_email = RateLimiter(5, 15 * 60)
login_failures_by_ip = RateLimiter(30, 15 * 60)
# Confirmation and reset mails: 3 per address and 20 per IP per hour (no mail bombing).
mails_by_email = RateLimiter(3, 60 * 60)
mails_by_ip = RateLimiter(20, 60 * 60)

ALL = [login_failures_by_email, login_failures_by_ip, mails_by_email, mails_by_ip]

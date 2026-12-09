"""Rate limits for login, e-mails, the CV upload and the search (threat model of CS 2).

Two facts shape the limits (review of package B):

* **Real client IP.** On Azure every request arrives from the Container Apps ingress. The
  student's address is the last entry the ingress appends to ``X-Forwarded-For``; see
  ``client_ip``. Entries further left are written by the client and can be faked.
* **Many students share one IP.** In the HSG Wi-Fi a whole lecture hall leaves through the same
  public address. Limits per IP are therefore generous and only stop a single machine that
  tries hundreds of addresses. Limits that lock a person out are keyed by address **and** IP,
  so a stranger cannot lock someone else's account.

The limits per IP, address, student and pair are kept in the process, which is why the Container
App runs with **at most one replica** (maxReplicas 1, review of PR #4 by CS 2): with two, each
would count on its own and the login limits would double.

The **daily budgets** (``shared``: the mails, the CV calls) are counted in Postgres, in the table
rate_counts (review of PR #35 by CS 2): with minReplicas 0 the container stops after a quiet
phase, and in memory every counter started from zero again, so 80 sign-ups, a pause and 80 more
used up Brevo's 300 after a few rounds. In the database they hold across restarts. They count on
a pool of connections of their own (db.counting_sessions, second round), not on the one of the
requests, which hold their own connection while they count. Tests on SQLite count them in memory
(count_in_database is only called for Postgres, app/main.py).

The daily mail budget (#32, from the ninth round of the review of PR #14): sign-up, confirmation
and reset mails have their 80 (account_mails_total; the last 15 for resets of an account, fourth
review of PR #35), every other mail counts on mails_total
(200): 280 of Brevo's 300 in any 24 hours. Within the 200, session mails stop at 120, removals of
calendar entries at 40, and the mails students cause that must go out (a cancellation within 48
hours or with a point) at 25 (review of PR #35): the last 15 are kept for the tick's own mails
(FR-12, FR-29, FR-27), which wait for a later tick when they do not fit (app/services/jobs.py). Of
the 120, the session mails students cause stop at 90, so FR-12 keeps 30 (fourth review of PR #35).

Known limit: after a restart the limits in memory start from zero. Someone guessing passwords
slowly, with pauses longer than the scale-down, is not stopped by them; argon2 keeps each guess
slow. The same holds for the limits per student, pair and address (urgent_mails_by_sender,
deadline_mails_by_booker, removal_mails_by_sender, session_mails_by_sender and the others): an
account gets its share again after a pause (second review of PR #35 by CS 2). Mails and CV calls
still stay within their daily budgets, which are in the database.
"""

import logging
import threading
import time
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

from fastapi import Request
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import RateCount

log = logging.getLogger(__name__)


class RateLimiter:
    def __init__(self, limit: int, window_seconds: float, shared: str | None = None) -> None:
        self.limit = limit
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._calls = 0
        # A daily budget with one key ("all"): its name in rate_counts, counted in the database
        # once count_in_database was called (see the top).
        assert shared is None or window_seconds == DAY
        self.shared = shared

    def _in_database(self) -> bool:
        return self.shared is not None and _database is not None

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

    def left(self, key: str) -> int:
        """How many hits ``key`` has left in the window (FR-9 keeps room for others, package H)."""
        if self._in_database():
            used = _counted(self.shared)
            return 0 if used is None else self.limit - used  # unreadable: as if used up
        with self._lock:
            hits = self._prune(key, time.monotonic())
            return self.limit - len(hits or ())

    def blocked(self, key: str) -> bool:
        if self._in_database():
            return self.left(key) <= 0
        with self._lock:
            hits = self._prune(key, time.monotonic())
            return hits is not None and len(hits) >= self.limit

    def hit(self, key: str) -> None:
        if self._in_database():
            _count([(self.shared, 1, None, None)])
            return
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

    def undo(self, key: str, weight: int = 1, at: datetime | None = None) -> None:
        """Take back the last ``weight`` hits of ``key``: the request they counted did not happen
        after all (connecting a calendar while no process was free, sixth round). ``at``: hits
        that were counted for that hour (try_hit_all), like the cancellations of FR-12 paid ahead
        for a booking that is cancelled otherwise (third review of PR #35 by CS 2); in memory
        (tests) the last ones."""
        if self._in_database():
            _take_back(self.shared, weight, at)
            return
        with self._lock:
            hits = self._prune(key, time.monotonic())
            for _ in range(weight):
                if hits:
                    hits.pop()
            if hits is not None and not hits:
                del self._hits[key]

    def reset(self, key: str | None = None) -> None:
        if self._in_database():
            _forget(self.shared)
            return
        with self._lock:
            if key is None:
                self._hits.clear()
            else:
                self._hits.pop(key, None)

    def __len__(self) -> int:
        return len(self._hits)


def try_hit_all(
    *checks: tuple[RateLimiter, str]
    | tuple[RateLimiter, str, int]
    | tuple[RateLimiter, str, int, datetime],
) -> bool:
    """Like ``try_hit`` for several limits at once, all or nothing: if one is reached, none is
    counted (review of PR #13). Chained ``try_hit`` calls would count the earlier limits for a
    request that a later one refuses. The locks are taken in a fixed order, so two calls with
    the same limiters cannot wait for each other. A third value counts the hit that many times
    (session_mail.py: a mail that pays its removal ahead). A fourth, for a budget in the database,
    counts it for that hour instead of the current one: a mail paid ahead for the hour in which it
    will go (FR-12, third review of PR #35 by CS 2); in memory (tests) it counts now.

    The limits in memory are checked and counted first, under their locks, and the locks are
    released before the budgets in the database are counted, in one transaction (third review:
    held while counting waited up to 5 s for the pool of the budgets, they held up every request
    with the same limiter). A refusal there takes the hits in memory back. In between, another
    request may be refused because of them: a refusal too many, never a mail too many."""
    weights: dict[tuple[int, str], int] = {}
    in_database: list[tuple[str, int, int | None, datetime | None]] = []
    by_id = {}
    for limiter, key, *rest in checks:
        weight = rest[0] if rest else 1
        at = rest[1] if len(rest) > 1 else None
        if limiter._in_database():
            in_database.append((limiter.shared, weight, limiter.limit, at))
            continue
        by_id[id(limiter)] = limiter
        weights[id(limiter), key] = weights.get((id(limiter), key), 0) + weight
    limiters = sorted(by_id.values(), key=id)
    now = time.monotonic()
    with _all_locked(limiters):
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
    if not in_database or _count(in_database):
        return True
    with _all_locked(limiters):  # refused in the database: take back what was counted above
        for (limiter_id, key), weight in weights.items():
            hits = by_id[limiter_id]._hits.get(key)
            for _ in range(weight):
                if hits and now in hits:
                    hits.remove(now)
            if hits is not None and not hits:
                del by_id[limiter_id]._hits[key]
    return False


@contextmanager
def _all_locked(limiters: list[RateLimiter]) -> Iterator[None]:
    for limiter in limiters:
        limiter._lock.acquire()
    try:
        yield
    finally:
        for limiter in reversed(limiters):
            limiter._lock.release()


# The budgets in the database (review of PR #35 by CS 2). Counted per hour of UTC: a budget is the
# sum of the current hour and the 24 before, so its window is 24 to 25 hours, never less than the
# 24 of Brevo's daily limit; and of the hours ahead, which hold mails paid ahead (_count).
_database: Callable[[], Session] | None = None
_LOCK = 3207  # pg_advisory_xact_lock: one transaction at a time checks and counts the budgets
_KEEP = timedelta(days=2)  # older rows are deleted


def count_in_database(make_session: Callable[[], Session] | None) -> None:
    """Count the budgets (``shared``) in the table rate_counts from now on; None: in memory."""
    global _database
    _database = make_session


def _hour(now: datetime) -> datetime:
    return now.replace(minute=0, second=0, microsecond=0)


def _sums(db: Session, names, now: datetime) -> dict[str, int]:
    since = _hour(now) - timedelta(seconds=DAY)
    rows = db.execute(
        select(RateCount.name, func.sum(RateCount.n))
        .where(RateCount.name.in_(list(names)), RateCount.hour >= since)
        .group_by(RateCount.name)
    )
    return {name: int(n) for name, n in rows}


def _counted(name: str) -> int | None:
    try:
        with _database() as db:
            return _sums(db, [name], datetime.now(UTC)).get(name, 0)
    except SQLAlchemyError:
        log.exception("Reading the budget %s failed", name)
        return None


def _count(entries: list[tuple[str, int, int | None, datetime | None]]) -> bool:
    """Check and count several budgets together, all or nothing: ``(name, weight, limit, at)``,
    no check for a limit of None, counted for the hour of ``at`` or the current one. Under an
    advisory lock, so two requests at the same moment cannot both pass the last free place. If
    the database fails, nothing is counted and the caller is refused (no mail rather than more
    than the budget).

    A budget is the sum from 24 hours ago on, also of hours still ahead: a mail paid ahead counts
    from now until a day after the hour it goes, so the day it goes has room for it (third review
    of PR #35 by CS 2: counted in the hour of the reminder, the cancellation went a day later on
    top of that day's budget)."""
    now = datetime.now(UTC)
    needed: dict[str, int] = {}
    limits: dict[str, int | None] = {}
    for name, weight, limit, _ in entries:
        needed[name] = needed.get(name, 0) + weight
        limits[name] = limit
    try:
        with _database() as db, db.begin():
            db.execute(select(func.pg_advisory_xact_lock(_LOCK)))
            used = _sums(db, needed, now)
            for name, weight in needed.items():
                limit = limits[name]
                if limit is not None and used.get(name, 0) + weight > limit:
                    return False
            for name, weight, _, at in entries:
                row = insert(RateCount).values(name=name, hour=_hour(at or now), n=weight)
                db.execute(
                    row.on_conflict_do_update(
                        index_elements=[RateCount.name, RateCount.hour],
                        set_={"n": RateCount.n + row.excluded.n},
                    )
                )
            db.execute(delete(RateCount).where(RateCount.hour < _hour(now) - _KEEP))
        return True
    except SQLAlchemyError:
        # the caller then logs its limit as reached: it is this error (second review of #35)
        log.exception("Counting %s in the database failed; refused", ", ".join(needed))
        return False


def _take_back(name: str, weight: int, at: datetime | None) -> None:
    """undo for a budget in the database: ``weight`` less in the hour of ``at``, or one at a time
    in the latest hour up to now that has one (not in one ahead, which a mail paid ahead holds)."""
    now = datetime.now(UTC)
    try:
        with _database() as db, db.begin():
            db.execute(select(func.pg_advisory_xact_lock(_LOCK)))
            if at is not None:
                db.execute(
                    update(RateCount)
                    .where(RateCount.name == name, RateCount.hour == _hour(at))
                    .values(n=func.greatest(RateCount.n - weight, 0))
                )
                return
            for _ in range(weight):
                hour = db.scalar(
                    select(func.max(RateCount.hour)).where(
                        RateCount.name == name, RateCount.n > 0, RateCount.hour <= _hour(now)
                    )
                )
                if hour is None:
                    return
                db.execute(
                    update(RateCount)
                    .where(RateCount.name == name, RateCount.hour == hour)
                    .values(n=RateCount.n - 1)
                )
    except SQLAlchemyError:
        log.exception("Taking back a hit of %s failed", name)


def _forget(name: str) -> None:
    with _database() as db, db.begin():
        db.execute(delete(RateCount).where(RateCount.name == name))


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

# #52: wrong passwords when deleting the account, per account: a stolen session (e.g. an unlocked
# laptop) cannot guess the password to delete the account
delete_account_by_user = RateLimiter(5, 15 * MINUTE)

# «Receive e-mails again» (app/api/profile.py, lift_mail_block): each try asks Brevo with the key of
# the whole app, and requests sent together all find the block still stored before the first one
# clears it (review of PR #82 by CS 2). Per account; only tries that reach Brevo count.
mail_unblocks_by_user = RateLimiter(5, 15 * MINUTE)

# E-mails (confirmation, hint, reset).
mails_by_account_and_ip = RateLimiter(3, HOUR)  # the student's own repeats: answer 429
mails_by_account = RateLimiter(10, DAY)  # protects an inbox: further requests send nothing
mails_by_ip = RateLimiter(100, HOUR)
# And per day (fourth review of PR #35 by CS 2): with the 100 an hour alone, one machine used up the
# account mails below in about a second. 60 leave a lecture hall on HSG Wi-Fi room for 50 sign-ups
# and some repeats (tests/api/test_rate_limits.py), so one IP cannot use up the 65 of everyone,
# until the next restart: like every limit per IP it is in memory and starts from zero after a
# deploy or a scale-down (minReplicas 0); a ``shared`` name would not help, in the database a budget
# counts for all keys together (fifth review). And one device locks its network (HSG Wi-Fi) out of
# sign-up and reset for a day with 60 requests to made-up addresses; before, 80 did that for all.
mails_by_ip_day = RateLimiter(60, DAY)
# Every mail but sign-up, confirmation and reset (#32): together with account_mails_total the 280
# of Brevo's 300. Before, cancellations within 48 h, those with a point and the tick's mails counted
# on 280 for all mails, and sign-up and reset only on their own 80: 360 in one day. Both in the
# database, like every budget marked ``shared`` (see the top).
mails_total = RateLimiter(200, DAY, shared="mails")
# Sign-up, confirmation and reset mails together (review of PR #14 by CS 2, eighth round): they need
# no account (100 per hour and IP, made-up addresses), and without a cap of their own they could
# use up the mails about sessions, so not even a cancellation shortly before a session went out.
# Only on this cap, not on mails_total (#32).
account_mails_total = RateLimiter(80, DAY, shared="account_mails")
# Of the 80, any request can use 65; the last 15 only go to resets for addresses with an account
# (fourth review of PR #35 by CS 2): one machine used up the 80 in about a second with resets to
# made-up addresses (100 an hour per IP), and sign-up and reset answered 503 to everyone for a day.
# A reset counts on the 65 for every address, so nobody can tell from the answers which ones have
# an account; when they are used up, it answers 202 all the same, and only a reset for an address
# with an account takes one of the 15, after the answer (auth._send_reset_link). A limit per IP and
# day well below 80 would have locked out a lecture hall on HSG Wi-Fi (50 sign-ups from one IP);
# with mails_by_ip_day (60), sign-ups with made-up addresses from 2 IPs can still use up the 65 for
# a day, and then resets to two guessable addresses with an account (10 per inbox and day) from two
# IPs the 15 (fifth review; it tells nothing about accounts): a check that a human is asking
# (Turnstile) is a service from outside, an open decision (docs/threat-model.md).
open_account_mails_total = RateLimiter(65, DAY, shared="open_account_mails")
# FR-9 reminders (package H) are session mails: they count towards session_mails_total (and so
# within the 200 of mails_total), and take at most this share of it, so booking and setup mails keep
# room (security review of package H, adapted after #14); at most 3 sessions (6 mails) per pair of
# students a day, so a few accounts that book each other cannot use up the share of everyone else
# (second round). Per pair, not per student: otherwise someone who books another student's slots
# again and again would use up that student's reminders for sessions with others (automated security
# review). Over a limit, the next tick tries again.
reminder_mails_total = RateLimiter(60, DAY, shared="reminder_mails")
reminder_mails_by_pair = RateLimiter(6, DAY)
# And at most 3 sessions (6 mails) a day per booker, who causes them (second automated security
# review; 3 instead of 5 after #14, so it takes 10 accounts to use up the 60): otherwise one
# account that books the slots of many students would get around the pair limit. Keyed on the
# booker only, so nobody can use up someone else's share.
reminder_mails_by_booker = RateLimiter(6, DAY)
# Package H: the mail when a connected calendar has not been read for 24 h is a session mail too,
# at most 20 a day: an outage of one provider fails every calendar at once (security review of
# package H, part 2). Over it, the next tick tries again.
calendar_mails_total = RateLimiter(20, DAY, shared="calendar_mails")

# CV upload: every call costs money at the LLM provider (CS 2, FR-19).
cv_requests_by_ip = RateLimiter(150, HOUR)  # every request, before the body is read (review #7)
# A lecture hall on HSG Wi-Fi shares one IP: room for 30 students who retry once or twice
# (own /code-review of #7; 10 locked out the demo). The bill is capped by cv_total.
cv_by_ip = RateLimiter(60, HOUR)
# One IP must not use up the shared budget (automated security review of #7): a lecture hall
# gets 80 a day, so at least 3 IPs are needed to exhaust cv_total.
cv_by_ip_day = RateLimiter(80, DAY)
# Caps the daily bill (50 users, NFR-7), in the database, so also across restarts (review of #35)
cv_total = RateLimiter(200, DAY, shared="cv")

# #55: PDFs of sessions, per student; every upload counts before its body is read. In memory like
# the other limits per student; the space of all files together is checked in the table itself.
session_files_by_student = RateLimiter(20, DAY)

# Mails about sessions (FR-8, FR-10, FR-36, FR-37). Booking, changing the setup and cancelling early
# cost nothing, so they have limits of their own, not mails_by_account: otherwise someone could use
# up another student's limit and block their reset mails (review of FR-10). Session mails,
# removals of calendar entries and urgent mails together stay below mails_total: 120 + 40 + 25 of
# 200, so the tick's own mails keep 15 a day (review of PR #14, sixth round; #32 and the review
# of PR #35, see the top). Removals have a cap of their own, so entries gathered over many days
# cannot use up the day's mails when they are removed at once.
session_mails_total = RateLimiter(120, DAY, shared="session_mails")
# Of the 120, the mails students cause (session_mail.send) take at most 90, so the tick keeps 30 for
# the reminders and deadlines of FR-12 (fourth review of PR #35 by CS 2: 4 accounts with their 30
# each filled the 120, setup_deadlines could not pay, and other bookings lost their reminder and
# deadline from 36 h before the start on). FR-9 and the calendar mails leave the same 30
# (jobs.KEEP_FOR_OTHERS). 3 accounts fill the 90, as 4 filled the 120 before.
student_session_mails_total = RateLimiter(90, DAY, shared="student_session_mails")
removal_mails_total = RateLimiter(40, DAY, shared="removal_mails")
# A cancellation that costs a point (session_mail.send, always=True) or comes within 48 hours of
# the start (urgent): past the caps above, which others can fill, but
# on a cap of its own (review of PR #35 by CS 2: before only on mails_total, so 7 accounts that
# cancelled 24 to 48 hours ahead, for free, used up the 200 and the tick's mails with them).
urgent_mails_total = RateLimiter(25, DAY, shared="urgent_mails")
# Of these 25, the ones without a point (24 to 48 hours ahead) take at most 15, so the ones with a
# point always have 10 (third review of PR #35 by CS 2): before, 5
# accounts that cancelled 5 sessions each 30 hours ahead, for free and every day, filled the 25,
# and a cancellation 3 hours ahead did not reach the partner.
free_urgent_mails_total = RateLimiter(15, DAY, shared="free_urgent_mails")
# And at most 5 a day per student who cancels without a point: a cancellation 24 to 48 hours
# ahead costs nothing and can be repeated, so 3 accounts are needed to fill the 15 of them (5
# before free_urgent_mails_total, for the 25). Its own limit,
# not the 30 below, which a student with several bookings that day may have used already. One with
# a point has no limit per student (second review of PR #35 by CS 2): the fourth point suspends
# for 120 days (FR-28), so an account sends at most four, and the partner must learn of it.
urgent_mails_by_sender = RateLimiter(5, DAY)
# And per student who causes them (seventh round): otherwise 2 or 3 accounts that gather sessions
# for a few days and then turn invitations off use up the 40 for everyone, every day.
removal_mails_by_sender = RateLimiter(15, DAY)
# FR-12 (review of PR #35 by CS 2): the two reminders of a booking whose setup is not agreed, and
# the two cancellations that may follow, counted together at the reminder: 4 per booking, so 5
# bookings a day per booker get the reminder. On a limit of its own, not on
# session_mails_by_sender: when those 30 were used up (8 bookings with invitations, or a setup saved
# again and again), the reminder fell out of its window and the deadline with it. Further bookings
# of the booker in the window (up to 15, MAX_UPCOMING_BOOKINGS) are under the deadline too, with
# their cancellations paid ahead (third review: before they were never reminded and so never
# cancelled, a cheap way to hold slots without a setup), and only the student with the slot is
# reminded (fourth review), at most 5 a day per booker (owner_reminders_by_booker below); so one
# booker causes at most 5 * 4 + 5 * 3 = 35 of these mails a day. The cancellations are paid ahead on
# mails_total and session_mails_total as well (second round: counted only on mails_total when they
# went, 4 accounts that booked and agreed on nothing used up the 25 for urgent mails), for the hour
# of the deadline, when they go (third round: counted in the hour of the reminder, they went a day
# later on top of that day's budget), given back when the booking is cancelled otherwise
# (session_mail.give_back_deadline), and remove their entries on removal_mails_by_sender of the
# booker.
deadline_mails_by_booker = RateLimiter(20, DAY)
# Over that limit only the student with the slot is reminded (1 mail and the 2 cancellations paid
# ahead), at most 5 bookings a day per booker (fifth review of PR #35 by CS 2): without a limit of
# their own, a few confirmed accounts that book each other's slots and agree on nothing took the 30
# that FR-12 keeps of session_mails_total, 10 such bookings (30 mails) per account. Beyond the 10
# bookings a day a booker gets reminded, a booking is neither reminded nor cancelled, as when the
# budget is full (jobs._pay_setup_reminder): its slot stays booked until the start.
owner_reminders_by_booker = RateLimiter(5, DAY)
# Every mail a student causes, also to themselves (review of PR #14 by CS 2, fourth round): one
# account can cause at most a quarter of session_mails_total (a fifth before #32 lowered it to 120).
# A mail that brings a calendar entry counts twice here (fifth round), since its removal later
# counts on no limit of the student. About 3 to 4 sessions a day with invitations to both and a
# setup saved twice (sixth round: 30 instead of 20); beyond that a mail is skipped, also the
# partner's confirmation (FR-8, docs/calendar.md).
session_mails_by_sender = RateLimiter(30, DAY)

# Per kind (review of PR #14 by CS 2, third round): per recipient and sender, so one partner who
# saves the setup again and again cannot use up the mails another student gets from everyone else;
# per recipient, so several accounts together cannot flood one inbox.
# Cancellation mails (FR-10): booking and cancelling early again and again.
cancel_mails_by_pair = RateLimiter(5, DAY)
cancel_mails_by_recipient = RateLimiter(15, DAY)
cancel_mails_by_sender = RateLimiter(10, DAY)  # to others

# Calendar invitations (FR-36, FR-37): after a booking and every setup change both students get
# the updated entry. A bit higher, for normal back and forth.
invitation_mails_by_pair = RateLimiter(10, DAY)
invitation_mails_by_recipient = RateLimiter(50, DAY)
# #54, review of #77: a declined proposal mails the one who proposed it. A pair of its own (the
# proposer and their partner), so declines never use up the pairs that carry calendar entries:
# neither the mail that moves the proposer's entry when a new time is accepted, nor the
# proposer's own entries. Each decline answers a proposal, so a pair gets at most as many as
# the proposer sends.
decline_mails_by_pair = RateLimiter(10, DAY)

# Turning invitations on again sends the entries of the sessions already booked (FR-36): at most
# this many a day, and like every mail a student causes on session_mails_by_sender (fifth round).
calendar_resends_by_student = RateLimiter(15, DAY)  # each counts 2 of the 30 anyway

# Replies to calendar invitations (#66, app/services/replies.py). The webhook is public (its URL
# stands in the TXT record of the domain): at most this many calls an hour are read at all, so a
# flood cannot keep the app busy; further ones are answered and dropped, as before #66. Per IP
# first (review of #67 by Luggias): one machine cannot use up the calls of all, and Forward Email
# posts from a few servers, each far below it. Many machines still can (threat model).
calendar_replies_by_ip = RateLimiter(100, HOUR)
calendar_replies = RateLimiter(300, HOUR)
# The mail «still takes place» after a decline: one per entry the student got, on mails_total,
# session_mails_total and, as one a student causes, student_session_mails_total and
# session_mails_by_sender, at most this many a day per student (review of #67: declining, sending
# the entry again and declining once more would use up the mails of all) and for everyone together.
decline_mails_by_student = RateLimiter(2, DAY)
decline_mails_total = RateLimiter(10, DAY, shared="decline_mails")

# Connecting a calendar (FR-31): each try makes the server fetch a link the student typed, for up to
# 40 seconds. Without a limit one student could tie up the app or use it against another server
# (review of the calendar).
calendar_connects_by_student = RateLimiter(10, HOUR)

# The token of the video call (ADR-0006): only the two students of a session get one, and only
# around it, so there is little to gain. A limit per student anyway, like the routes of auth.py
# (second review of #34 by CS 2). Each load of the call page takes one and "Join" another (review of
# #37 by CS 2): 60 leave room for 30 tries, enough for reloading on a bad connection. Every request
# counts.
call_tokens_by_student = RateLimiter(60, HOUR)

# The search (FR-5) shows a card per match with GPA, semester, internships per tier and LinkedIn
# (#51), up to 50 per call. Without a limit one account could go through all filters by script and
# collect a table of everyone with a free slot (review CS 1 of #68). Each filter change is one
# search; 300 an hour is far more than a person clicks, and stops a script after a few rounds.
searches_by_student = RateLimiter(300, HOUR)

ALL = [
    confirm_by_link,
    delete_account_by_user,
    mail_unblocks_by_user,
    cv_requests_by_ip,
    cv_by_ip,
    cv_by_ip_day,
    cv_total,
    session_files_by_student,
    login_by_account_and_ip,
    login_by_account,
    login_by_ip,
    mails_by_account_and_ip,
    mails_by_account,
    mails_by_ip,
    mails_by_ip_day,
    mails_total,
    account_mails_total,
    open_account_mails_total,
    session_mails_total,
    student_session_mails_total,
    removal_mails_total,
    urgent_mails_total,
    free_urgent_mails_total,
    urgent_mails_by_sender,
    deadline_mails_by_booker,
    owner_reminders_by_booker,
    removal_mails_by_sender,
    session_mails_by_sender,
    cancel_mails_by_pair,
    reminder_mails_total,
    reminder_mails_by_pair,
    reminder_mails_by_booker,
    calendar_mails_total,
    cancel_mails_by_recipient,
    cancel_mails_by_sender,
    invitation_mails_by_pair,
    invitation_mails_by_recipient,
    decline_mails_by_pair,
    calendar_resends_by_student,
    calendar_replies_by_ip,
    calendar_replies,
    decline_mails_by_student,
    decline_mails_total,
    calendar_connects_by_student,
    call_tokens_by_student,
    searches_by_student,
]

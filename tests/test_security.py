"""Passwords: at most security.MAX_PARALLEL_HASHES argon2 checks at once (A20, CS 1).

In the load test of NFR-7 on Azure, 50 logins at once had the container killed: each check takes
64 MiB, 16 at once took 1 GiB (docs/reviews/nfr7-nfr8-systemtest.md). A stand-in for argon2
counts how many run at the same moment, so the tests need neither the memory nor the time.
"""

import threading
import time
from collections.abc import Callable

import pytest
from argon2.exceptions import VerifyMismatchError

from app.services import security

CALLERS = 12


class CountingHasher:
    """Stands in for argon2's PasswordHasher: counts how many checks run at the same moment."""

    def __init__(self, wrong: bool = False) -> None:
        self.wrong = wrong
        self.lock = threading.Lock()
        self.running = 0
        self.most = 0
        self.calls = 0

    def _run(self) -> None:
        with self.lock:
            self.calls += 1
            self.running += 1
            self.most = max(self.most, self.running)
        time.sleep(0.02)
        with self.lock:
            self.running -= 1

    def hash(self, password: str) -> str:
        self._run()
        return "hash"

    def verify(self, password_hash: str, password: str) -> bool:
        self._run()
        if self.wrong:
            raise VerifyMismatchError("wrong")
        return True


def _at_once(call: Callable[[], object]) -> None:
    """CALLERS threads start ``call`` at the same moment; fails instead of hanging."""
    start = threading.Barrier(CALLERS)

    def caller() -> None:
        start.wait()
        call()

    # daemon: a turn that is never given back must fail the test, not keep pytest from ending
    threads = [threading.Thread(target=caller, daemon=True) for _ in range(CALLERS)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)
    assert not any(thread.is_alive() for thread in threads), "a caller never got its turn"


@pytest.mark.parametrize(
    "call",
    [
        lambda: security.hash_password("a long password"),
        lambda: security.verify_password("hash", "a long password"),
    ],
    ids=["hash", "verify"],
)
def test_a20_at_most_two_argon2_checks_run_at_once(
    monkeypatch: pytest.MonkeyPatch, call: Callable[[], object]
):
    hasher = CountingHasher()
    monkeypatch.setattr(security, "_hasher", hasher)
    _at_once(call)
    assert security.MAX_PARALLEL_HASHES == 2
    assert hasher.calls == CALLERS
    assert hasher.most == security.MAX_PARALLEL_HASHES


def test_a20_a_wrong_password_gives_its_turn_back(monkeypatch: pytest.MonkeyPatch):
    """Login, confirmation and deleting the account check wrong passwords all the time; a turn
    lost on each would leave no check after two of them."""
    hasher = CountingHasher(wrong=True)
    monkeypatch.setattr(security, "_hasher", hasher)
    _at_once(lambda: security.verify_password("hash", "wrong password"))
    assert hasher.calls == CALLERS
    monkeypatch.setattr(security, "_hasher", CountingHasher())
    _at_once(lambda: security.verify_password("hash", "a long password"))


def test_a20_real_argon2_still_checks_passwords():
    stored = security.hash_password("a long password")
    assert security.verify_password(stored, "a long password")
    assert not security.verify_password(stored, "wrong password")
    assert not security.verify_password("not a hash", "a long password")

"""Passwords and one-time tokens. FR-24, NFR-1."""

import hashlib
import secrets
import threading

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

_hasher = PasswordHasher()  # argon2id with the library's current recommended parameters

# Each check takes 64 MiB while it runs (the library's memory_cost), and the routes run in up to 40
# threads. In the load test of NFR-7 on Azure, 50 logins at once filled the 1 GiB of the container
# and it was killed (exit code 137, docs/reviews/nfr7-nfr8-systemtest.md); a dozen login requests
# with any address did the same (threat model, A20). So at most this many run at once, the others
# wait: about 300 MiB with the app itself. More would not be faster: the CPU (0.5 vCPU) is the
# limit, not the number of threads. A waiting request still holds its thread; callers give back
# their connection and row locks before (app/api/auth.py), and A20 says what is left open.
MAX_PARALLEL_HASHES = 2
_hashing = threading.BoundedSemaphore(MAX_PARALLEL_HASHES)

MIN_PASSWORD_LENGTH = 10  # FR-24
MAX_PASSWORD_LENGTH = 128  # long enough for passphrases, short enough to stop hashing abuse


def hash_password(password: str) -> str:
    with _hashing:
        return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        with _hashing:
            return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


# Verifying against this hash when the e-mail is unknown costs the same time as a real check,
# so response times do not reveal which addresses have an account.
DUMMY_HASH = hash_password("not-a-real-password-just-for-timing")


def new_token() -> tuple[str, str]:
    """A random token for a link or cookie, and its hash. Only the hash is stored."""
    token = secrets.token_urlsafe(32)
    return token, hash_token(token)


def hash_token(token: str) -> str:
    """SHA-256 is enough here: the token has 256 random bits, nothing to brute-force."""
    return hashlib.sha256(token.encode()).hexdigest()

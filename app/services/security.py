"""Passwords and one-time tokens. FR-24, NFR-1."""

import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

_hasher = PasswordHasher()  # argon2id with the library's current recommended parameters

MIN_PASSWORD_LENGTH = 10  # FR-24
MAX_PASSWORD_LENGTH = 128  # long enough for passphrases, short enough to stop hashing abuse


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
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

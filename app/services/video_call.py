"""Video call in the app with the Zoom Video SDK (ADR-0006, an extension of FR-11).

The backend only signs a short-lived token; audio and video run between the browsers and Zoom's
servers in Germany and the Netherlands. Nothing of the call is stored here, only the session name.
Token format: developers.zoom.us/docs/video-sdk/auth/ (HS256 JWT).
"""

import base64
import hashlib
import hmac
import json
import secrets
import uuid
from datetime import datetime, timedelta

# NFR-5: Zoom honours these only because they are also the only regions enabled in the account.
GEO_REGIONS = "DE,NL"
# The shortest validity Zoom accepts. A token cannot be revoked: after a cancellation, whoever
# fetched one just before can still join for this long (ADR-0006, "Storno während eines Calls").
TOKEN_LIFETIME = timedelta(minutes=30)
# The call opens 15 minutes before the start, to test camera and microphone in time (#76, was 10).
OPENS_MINUTES = 15
OPENS_BEFORE = timedelta(minutes=OPENS_MINUTES)
CLOSES_AFTER = timedelta(minutes=30)  # and gives no new tokens 30 minutes after the planned end
HOST, PARTICIPANT = 1, 0


def window(
    start: datetime, duration_minutes: int, ended_at: datetime | None = None
) -> tuple[datetime, datetime]:
    """From when until when the two students get a token. #54: a session one of the two ended
    early closes then, so no page offers the call any more (review of #61 by CS 2)."""
    closes = start + timedelta(minutes=duration_minutes) + CLOSES_AFTER
    if ended_at is not None:
        closes = min(closes, ended_at)
    return start - OPENS_BEFORE, closes


def new_topic() -> str:
    """32 random characters: nobody can guess the session from outside."""
    return secrets.token_urlsafe(24)


def _b64(data: dict) -> str:
    raw = json.dumps(data, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def sign_token(key: str, secret: str, topic: str, role: int, now: datetime) -> str:
    """The JWT the browser joins with. `user_key` is random, not the student's ID."""
    iat = int(now.timestamp()) - 30  # a little clock skew, as in Zoom's sample
    payload = {
        "app_key": key,
        "role_type": role,
        "tpc": topic,
        "version": 1,
        "iat": iat,
        "exp": iat + int(TOKEN_LIFETIME.total_seconds()),
        "user_key": str(uuid.uuid4()),
        "geo_regions": GEO_REGIONS,
    }
    unsigned = f"{_b64({'alg': 'HS256', 'typ': 'JWT'})}.{_b64(payload)}"
    signature = hmac.new(secret.encode(), unsigned.encode(), hashlib.sha256).digest()
    return f"{unsigned}.{base64.urlsafe_b64encode(signature).rstrip(b'=').decode()}"

"""Background jobs, run by ``POST /internal/tick`` every 10 minutes (Azure Container Apps Job).

Every job must be safe to run twice or late: it only looks at the current state and ``now``.
"""

from datetime import datetime

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.models import AuthSession, PasswordResetToken, PendingRegistration


def delete_expired(db: Session, now: datetime) -> dict[str, int]:
    """FR-23: profiles whose confirmation link was not clicked within 24 h are deleted.
    Expired login sessions and reset links go as well (they are useless and hold hashes)."""
    counts = {}
    for name, model in [
        ("pending_registrations", PendingRegistration),
        ("auth_sessions", AuthSession),
        ("password_reset_tokens", PasswordResetToken),
    ]:
        result = db.execute(delete(model).where(model.expires_at <= now))
        counts[name] = result.rowcount
    db.commit()
    return counts

import hashlib
import secrets
from datetime import datetime, timedelta, timezone


INVITATION_EXPIRY_HOURS = 24


def generate_invitation_token() -> str:
    """Generate a cryptographically secure invitation token."""
    return secrets.token_urlsafe(32)


def hash_invitation_token(token: str) -> str:
    """Return the SHA-256 hash of an invitation token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def get_invitation_expiry() -> datetime:
    """Return the invitation expiration timestamp in UTC."""
    return datetime.now(timezone.utc) + timedelta(
        hours=INVITATION_EXPIRY_HOURS
    )


def is_invitation_valid(invitation) -> bool:
    """Check whether an invitation is unused and unexpired."""
    now = datetime.now(timezone.utc)

    expires_at = invitation.expires_at

    # Handle naive timestamps defensively.
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    return (
        invitation.accepted_at is None
        and expires_at > now
    )

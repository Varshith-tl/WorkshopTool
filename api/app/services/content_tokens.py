"""Capability tokens for the content host — Technical PRD §3.2.

The content host serves AI-authored documents from a different origin and has no
session auth at all. It cannot have any: a cookie readable there is a cookie the
sandbox story assumes does not exist.

So the capability travels in the URL. A token is an HMAC over (version id,
expiry) — it grants exactly one document for a bounded time, and forging one
requires the signing key.
"""

import base64
import hmac
import time
from hashlib import sha256

from app.config import get_settings

DEFAULT_TTL_SECONDS = 3600


class InvalidContentToken(ValueError):
    """Raised for a missing, malformed, forged, expired, or mismatched token."""


def _sign(message: str) -> str:
    digest = hmac.new(get_settings().session_secret.encode(), message.encode(), sha256).digest()
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")


def sign_content_token(version_id: str, ttl_seconds: int = DEFAULT_TTL_SECONDS) -> str:
    expires_at = int(time.time()) + ttl_seconds
    return f"{expires_at}.{_sign(f'{version_id}:{expires_at}')}"


def verify_content_token(version_id: str, token: str | None) -> None:
    """Raise InvalidContentToken unless the token grants exactly this document."""
    if not token or "." not in token:
        raise InvalidContentToken("Missing or malformed token")

    raw_expiry, _, signature = token.partition(".")
    try:
        expires_at = int(raw_expiry)
    except ValueError as exc:
        raise InvalidContentToken("Malformed token") from exc

    # compare_digest, not ==: a timing-leaky comparison on a signature is how
    # forgery becomes practical.
    expected = _sign(f"{version_id}:{expires_at}")
    if not hmac.compare_digest(signature, expected):
        raise InvalidContentToken("Token does not grant this document")

    if expires_at < int(time.time()):
        raise InvalidContentToken("Token has expired")

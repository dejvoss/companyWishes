"""
Recipient link tokens.

Tokens are derived, not stored: token = HMAC(TOKEN_SIGNING_KEY, purpose:public_id).
The database keeps only SHA-256(token) for lookups, so a database dump alone
does not reveal working links, yet the application can re-derive a link for
e-mails or a CSV export at any time (idempotent retries send the same link).
128 bits of entropy, URL-safe.
"""

import base64
import hashlib
import hmac

from django.conf import settings

TOKEN_BYTES = 16  # 128 bits


def derive_token(purpose: str, public_id) -> str:
    digest = hmac.new(
        settings.TOKEN_SIGNING_KEY.encode(),
        f"{purpose}:{public_id}".encode(),
        hashlib.sha256,
    ).digest()[:TOKEN_BYTES]
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def is_well_formed(token: str) -> bool:
    """Cheap pre-check so garbage never hits the database."""
    return len(token) == 22 and all(c.isalnum() or c in "-_" for c in token)

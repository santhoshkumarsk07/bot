"""Symmetric encryption for broker credentials at rest.

Broker API keys/secrets are encrypted with Fernet (AES-128-CBC + HMAC) before
they touch the database. The key is derived from the app SECRET_KEY, or set
explicitly via FERNET_KEY for key rotation independent of the JWT secret.

Never log or return decrypted secrets. The API only ever returns masked values.
"""
from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from .config import get_settings


def _fernet() -> Fernet:
    settings = get_settings()
    raw = getattr(settings, "fernet_key", "") or ""
    if raw:
        key = raw.encode()
    else:
        # Derive a stable 32-byte key from SECRET_KEY.
        digest = hashlib.sha256(settings.secret_key.encode()).digest()
        key = base64.urlsafe_b64encode(digest)
    return Fernet(key)


def encrypt(plaintext: str) -> str:
    if plaintext is None:
        plaintext = ""
    return _fernet().encrypt(plaintext.encode()).decode()


def decrypt(token: str) -> str:
    if not token:
        return ""
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        raise ValueError("Could not decrypt stored credential (key mismatch).")


def mask(value: str, keep: int = 4) -> str:
    """Mask a secret for display: show only the last `keep` chars."""
    if not value:
        return ""
    if len(value) <= keep:
        return "•" * len(value)
    return "•" * (len(value) - keep) + value[-keep:]

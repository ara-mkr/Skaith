"""Single-user authentication using Argon2id password hashing and optional TOTP."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time

import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

_HASHER = PasswordHasher()


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _HASHER.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    try:
        return _HASHER.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def verify_totp(secret: str, code: str) -> bool:
    """Verify a 6-digit RFC 6238 TOTP code."""
    if not secret.strip():
        return True
    return pyotp.TOTP(secret.strip()).verify(code.strip(), valid_window=1)


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def create_session_token(
    subject: str,
    secret_key: str,
    *,
    ttl_seconds: int = 8 * 3600,
) -> str:
    """Create an HMAC-SHA256 signed session token."""
    payload = {"sub": subject, "exp": int(time.time()) + ttl_seconds}
    encoded = _b64url(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    key = hashlib.sha256(secret_key.encode("utf-8")).digest()
    sig = _b64url(hmac.new(key, encoded.encode("ascii"), hashlib.sha256).digest())
    return f"{encoded}.{sig}"


def verify_session_token(token: str, secret_key: str) -> str | None:
    """Return subject if token signature is valid and unexpired, else None."""
    parts = token.split(".")
    if len(parts) != 2:
        return None
    encoded, sig = parts
    key = hashlib.sha256(secret_key.encode("utf-8")).digest()
    expected = _b64url(hmac.new(key, encoded.encode("ascii"), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected):
        return None
    padded = encoded + "=" * (-len(encoded) % 4)
    try:
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    if int(payload.get("exp", 0)) < int(time.time()):
        return None
    return str(payload.get("sub", ""))

"""Password hashing, JWT tokens, and field-level encryption.

- Passwords: Argon2id (argon2-cffi), with transparent rehash support.
- Tokens: short-lived access JWT + long-lived rotating refresh JWT. Refresh
  tokens carry a ``jti`` so they can be revoked/rotated server-side.
- Field encryption: Fernet (AES-128-CBC + HMAC) for sensitive stored values.
"""

from __future__ import annotations

import base64
import hashlib
import secrets
import uuid
from datetime import datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings
from app.core.indian import now_utc

_hasher = PasswordHasher()

ACCESS_TOKEN = "access"
REFRESH_TOKEN = "refresh"


# ---------------------------------------------------------------- passwords
def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        return _hasher.verify(stored_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False
    except Exception:
        return False


def needs_rehash(stored_hash: str) -> bool:
    try:
        return _hasher.check_needs_rehash(stored_hash)
    except InvalidHashError:
        return True


# ---------------------------------------------------------------- JWT
def _encode(claims: dict, ttl: timedelta, token_type: str) -> str:
    now = now_utc()
    payload = {
        **claims,
        "type": token_type,
        "iat": int(now.timestamp()),
        "exp": int((now + ttl).timestamp()),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def create_access_token(subject: str, *, roles: list[str]) -> str:
    return _encode(
        {"sub": subject, "roles": roles},
        timedelta(minutes=settings.jwt_access_ttl_minutes),
        ACCESS_TOKEN,
    )


def create_refresh_token(subject: str) -> tuple[str, str]:
    """Return (token, jti). The jti is stored server-side for rotation."""
    jti = uuid.uuid4().hex
    now = now_utc()
    payload = {
        "sub": subject,
        "type": REFRESH_TOKEN,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(days=settings.jwt_refresh_ttl_days)).timestamp()),
        "jti": jti,
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, jti


def decode_token(token: str, *, expected_type: str | None = None) -> dict:
    payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    if expected_type and payload.get("type") != expected_type:
        raise jwt.InvalidTokenError(f"expected {expected_type} token")
    return payload


def hash_token(token: str) -> str:
    """Deterministic hash for storing refresh-token references (never the raw token)."""
    return hashlib.sha256(token.encode()).hexdigest()


# ---------------------------------------------------------------- field encryption
def _fernet() -> Fernet:
    key = settings.field_encryption_key
    if not key:
        # Derive a stable dev key from the JWT secret so the app runs out of the
        # box; production MUST set BMA_FIELD_ENCRYPTION_KEY explicitly.
        digest = hashlib.sha256(settings.jwt_secret.encode()).digest()
        key = base64.urlsafe_b64encode(digest).decode()
    return Fernet(key.encode() if isinstance(key, str) else key)


def encrypt_field(plaintext: str) -> str:
    return _fernet().encrypt(plaintext.encode()).decode()


def decrypt_field(ciphertext: str) -> str:
    try:
        return _fernet().decrypt(ciphertext.encode()).decode()
    except InvalidToken as exc:  # pragma: no cover - defensive
        raise ValueError("could not decrypt field") from exc


def generate_fernet_key() -> str:
    return Fernet.generate_key().decode()


def random_token(length: int = 32) -> str:
    return secrets.token_urlsafe(length)


def new_jti() -> str:
    return uuid.uuid4().hex


def token_expiry_dt(kind: str) -> datetime:
    if kind == REFRESH_TOKEN:
        return now_utc() + timedelta(days=settings.jwt_refresh_ttl_days)
    return now_utc() + timedelta(minutes=settings.jwt_access_ttl_minutes)

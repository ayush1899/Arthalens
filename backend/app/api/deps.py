"""FastAPI dependencies: DB session, auth, RBAC and rate limiting."""

from __future__ import annotations

import time
from collections import defaultdict, deque
from collections.abc import Generator

from fastapi import Depends, Header, Request
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.errors import AuthError, PermissionError_, RateLimitError
from app.core.security import ACCESS_TOKEN, decode_token
from app.models.user import ROLE_ADMIN, ROLE_ANALYST, User

__all__ = [
    "client_ip",
    "get_current_user",
    "get_db",
    "get_optional_user",
    "rate_limit",
    "require_admin",
    "require_analyst",
    "require_roles",
]


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else ""


def _extract_token(request: Request, authorization: str | None) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    # Fallback to access cookie (for same-site browser usage)
    return request.cookies.get("bma_access")


def get_current_user(
    request: Request,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    token = _extract_token(request, authorization)
    if not token:
        raise AuthError("Not authenticated.")
    try:
        payload = decode_token(token, expected_type=ACCESS_TOKEN)
    except Exception as exc:
        raise AuthError("Invalid or expired token.") from exc
    user = db.get(User, payload.get("sub"))
    if not user or not user.is_active:
        raise AuthError("Account unavailable.")
    return user


def get_optional_user(
    request: Request,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User | None:
    try:
        return get_current_user(request, authorization, db)
    except AuthError:
        return None


def require_roles(*roles: str):
    def _dep(user: User = Depends(get_current_user)) -> User:
        if not set(roles).intersection(user.role_names):
            raise PermissionError_("Insufficient permissions.")
        return user

    return _dep


def require_admin(user: User = Depends(get_current_user)) -> User:
    if ROLE_ADMIN not in user.role_names:
        raise PermissionError_("Admin access required.")
    return user


def require_analyst(user: User = Depends(get_current_user)) -> User:
    if not {ROLE_ADMIN, ROLE_ANALYST}.intersection(user.role_names):
        raise PermissionError_("Analyst access required.")
    return user


# ----------------------------------------------------------- rate limiting
# In-memory sliding window per client IP. Production deployments put the API
# behind the reverse proxy and/or swap this for the Redis limiter (see docs).
_WINDOW_SECONDS = 60
_hits: dict[str, deque[float]] = defaultdict(deque)


def rate_limit(request: Request) -> None:
    ip = client_ip(request) or "unknown"
    now = time.monotonic()
    bucket = _hits[ip]
    while bucket and bucket[0] <= now - _WINDOW_SECONDS:
        bucket.popleft()
    if len(bucket) >= settings.rate_limit_per_minute:
        raise RateLimitError("Too many requests. Please slow down.")
    bucket.append(now)


def _reset_rate_limiter() -> None:
    """Test helper to clear limiter state."""
    _hits.clear()


def get_db_session() -> Generator[Session, None, None]:
    yield from get_db()

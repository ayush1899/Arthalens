"""Authentication and account lifecycle service."""

from __future__ import annotations

from datetime import timedelta

import pyotp
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AuthError, ConflictError, NotFoundError
from app.core.indian import now_utc
from app.core.security import (
    REFRESH_TOKEN,
    create_access_token,
    create_refresh_token,
    decrypt_field,
    encrypt_field,
    hash_password,
    hash_token,
    needs_rehash,
    random_token,
    verify_password,
)
from app.models.user import (
    ROLE_ADMIN,
    ROLE_ANALYST,
    ROLE_USER,
    Role,
    User,
    UserPreference,
    UserSession,
    VerificationToken,
)

DEFAULT_ROLES = [
    (ROLE_ADMIN, "Full administrative access"),
    (ROLE_ANALYST, "Can review models, news verification and data quality"),
    (ROLE_USER, "Standard end user"),
]


def ensure_roles(db: Session) -> dict[str, Role]:
    existing = {r.name: r for r in db.scalars(select(Role)).all()}
    for name, desc in DEFAULT_ROLES:
        if name not in existing:
            role = Role(name=name, description=desc)
            db.add(role)
            existing[name] = role
    db.flush()
    return existing


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email.lower()))


def register_user(
    db: Session, *, email: str, password: str, full_name: str = "", roles: list[str] | None = None
) -> tuple[User, str]:
    email = email.lower()
    if get_user_by_email(db, email):
        raise ConflictError("An account with this email already exists.")
    all_roles = ensure_roles(db)
    assigned = [all_roles[r] for r in (roles or [ROLE_USER]) if r in all_roles]
    user = User(
        email=email,
        full_name=full_name,
        password_hash=hash_password(password),
        roles=assigned or [all_roles[ROLE_USER]],
    )
    user.preferences = UserPreference(user=user)
    db.add(user)
    db.flush()
    verify_token = _issue_verification_token(db, user, "verify_email", ttl=timedelta(days=2))
    return user, verify_token


def _issue_verification_token(db: Session, user: User, purpose: str, *, ttl: timedelta) -> str:
    raw = random_token()
    db.add(
        VerificationToken(
            user_id=user.id,
            purpose=purpose,
            token_hash=hash_token(raw),
            expires_at=now_utc() + ttl,
        )
    )
    db.flush()
    return raw


def verify_email(db: Session, raw_token: str) -> User:
    token = db.scalar(
        select(VerificationToken).where(
            VerificationToken.token_hash == hash_token(raw_token),
            VerificationToken.purpose == "verify_email",
        )
    )
    if not token or token.used_at is not None or token.expires_at < now_utc():
        raise AuthError("Invalid or expired verification token.")
    user = db.get(User, token.user_id)
    if not user:
        raise NotFoundError("User not found.")
    user.is_email_verified = True
    token.used_at = now_utc()
    db.flush()
    return user


def authenticate(db: Session, *, email: str, password: str, totp: str | None = None) -> User:
    user = get_user_by_email(db, email)
    if not user or not verify_password(password, user.password_hash):
        raise AuthError("Invalid email or password.")
    if not user.is_active:
        raise AuthError("Account is disabled.")
    if user.mfa_enabled:
        if not totp:
            raise AuthError("MFA code required.", details={"mfa_required": True})
        if not _verify_totp(user, totp):
            raise AuthError("Invalid MFA code.")
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    user.last_login_at = now_utc()
    db.flush()
    return user


def issue_tokens(db: Session, user: User, *, user_agent: str = "", ip: str = "") -> tuple[str, str, UserSession]:
    access = create_access_token(user.id, roles=user.role_names)
    refresh, jti = create_refresh_token(user.id)
    session = UserSession(
        user_id=user.id,
        refresh_jti=jti,
        refresh_token_hash=hash_token(refresh),
        user_agent=user_agent[:255],
        ip_address=ip[:64],
        expires_at=now_utc() + timedelta(days=14),
        last_used_at=now_utc(),
    )
    db.add(session)
    db.flush()
    return access, refresh, session


def rotate_refresh(
    db: Session, raw_refresh: str, *, user_agent: str = "", ip: str = ""
) -> tuple[str, str, UserSession]:
    """Rotate a refresh token. Detects reuse of a revoked token (theft signal)."""
    from app.core.security import decode_token  # local import to avoid cycle at top

    try:
        payload = decode_token(raw_refresh, expected_type=REFRESH_TOKEN)
    except Exception as exc:
        raise AuthError("Invalid refresh token.") from exc

    jti = payload.get("jti")
    session = db.scalar(select(UserSession).where(UserSession.refresh_jti == jti))
    if not session:
        raise AuthError("Refresh session not found.")
    if session.revoked_at is not None:
        # Reuse of a revoked token: revoke the whole family for safety.
        _revoke_all_for_user(db, session.user_id)
        raise AuthError("Refresh token reuse detected; sessions revoked.")
    if session.expires_at < now_utc():
        raise AuthError("Refresh token expired.")

    user = db.get(User, session.user_id)
    if not user or not user.is_active:
        raise AuthError("Account unavailable.")

    # rotate: revoke old, issue new
    session.revoked_at = now_utc()
    db.flush()
    return issue_tokens(db, user, user_agent=user_agent, ip=ip)


def revoke_session(db: Session, user: User, session_id: str) -> None:
    session = db.get(UserSession, session_id)
    if not session or session.user_id != user.id:
        raise NotFoundError("Session not found.")
    session.revoked_at = now_utc()
    db.flush()


def _revoke_all_for_user(db: Session, user_id: str) -> None:
    for s in db.scalars(select(UserSession).where(UserSession.user_id == user_id)):
        if s.revoked_at is None:
            s.revoked_at = now_utc()
    db.flush()


def list_sessions(db: Session, user: User) -> list[UserSession]:
    return list(
        db.scalars(select(UserSession).where(UserSession.user_id == user.id).order_by(UserSession.created_at.desc()))
    )


# --------------------------------------------------------------- password reset
def create_password_reset(db: Session, email: str) -> str | None:
    user = get_user_by_email(db, email)
    if not user:
        return None  # do not leak existence
    return _issue_verification_token(db, user, "reset_password", ttl=timedelta(hours=1))


def confirm_password_reset(db: Session, raw_token: str, new_password: str) -> User:
    token = db.scalar(
        select(VerificationToken).where(
            VerificationToken.token_hash == hash_token(raw_token),
            VerificationToken.purpose == "reset_password",
        )
    )
    if not token or token.used_at is not None or token.expires_at < now_utc():
        raise AuthError("Invalid or expired reset token.")
    user = db.get(User, token.user_id)
    if not user:
        raise NotFoundError("User not found.")
    user.password_hash = hash_password(new_password)
    token.used_at = now_utc()
    _revoke_all_for_user(db, user.id)
    db.flush()
    return user


# --------------------------------------------------------------- MFA (TOTP)
def begin_mfa_setup(db: Session, user: User) -> tuple[str, str]:
    secret = pyotp.random_base32()
    user.mfa_secret_enc = encrypt_field(secret)
    db.flush()
    uri = pyotp.totp.TOTP(secret).provisioning_uri(name=user.email, issuer_name="Bharat Market Advisor")
    return secret, uri


def confirm_mfa(db: Session, user: User, code: str) -> None:
    if not _verify_totp(user, code):
        raise AuthError("Invalid MFA code.")
    user.mfa_enabled = True
    db.flush()


def disable_mfa(db: Session, user: User) -> None:
    user.mfa_enabled = False
    user.mfa_secret_enc = None
    db.flush()


def _verify_totp(user: User, code: str) -> bool:
    if not user.mfa_secret_enc:
        return False
    secret = decrypt_field(user.mfa_secret_enc)
    return pyotp.TOTP(secret).verify(code, valid_window=1)


# --------------------------------------------------------------- data rights
def export_user_data(db: Session, user: User) -> dict:
    """Return a portable export of the user's own data (no secrets)."""
    from app.models.portfolio import Alert, Portfolio, Watchlist

    portfolios = db.scalars(select(Portfolio).where(Portfolio.user_id == user.id)).all()
    watchlists = db.scalars(select(Watchlist).where(Watchlist.user_id == user.id)).all()
    alerts = db.scalars(select(Alert).where(Alert.user_id == user.id)).all()
    return {
        "account": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "roles": user.role_names,
            "created_at": user.created_at.isoformat() if user.created_at else None,
        },
        "preferences": (user.preferences.suitability if user.preferences else None),
        "portfolios": [{"id": p.id, "name": p.name, "benchmark": p.benchmark} for p in portfolios],
        "watchlists": [{"id": w.id, "name": w.name} for w in watchlists],
        "alerts": [{"id": a.id, "type": a.alert_type, "symbol": a.symbol} for a in alerts],
        "note": "Export contains your data only. Passwords and MFA secrets are never exported.",
    }


def delete_account(db: Session, user: User) -> None:
    """Deactivate and anonymise the account, revoke sessions (soft delete)."""
    _revoke_all_for_user(db, user.id)
    user.is_active = False
    user.email = f"deleted+{user.id}@deleted.invalid"
    user.full_name = ""
    user.mfa_enabled = False
    user.mfa_secret_enc = None
    db.flush()

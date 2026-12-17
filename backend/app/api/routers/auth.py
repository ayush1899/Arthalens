"""Authentication endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import client_ip, get_current_user, get_db, rate_limit
from app.core.config import settings
from app.core.errors import AuthError
from app.core.logging import get_logger
from app.models.user import User
from app.schemas.auth import (
    LoginRequest,
    MfaSetupResponse,
    MfaVerifyRequest,
    PasswordResetConfirm,
    PasswordResetRequest,
    RegisterRequest,
    SessionOut,
    SuitabilityProfile,
    TokenResponse,
    UserOut,
    VerifyEmailRequest,
)
from app.services import auth_service
from app.services.audit import record_audit

router = APIRouter()
log = get_logger("auth")

REFRESH_COOKIE = "bma_refresh"
ACCESS_COOKIE = "bma_access"


def _set_auth_cookies(response: Response, access: str, refresh: str) -> None:
    common: dict[str, Any] = {
        "httponly": True,
        "secure": settings.cookie_secure,
        "samesite": "lax",
        "path": "/",
    }
    if settings.cookie_domain:
        common["domain"] = settings.cookie_domain
    response.set_cookie(REFRESH_COOKIE, refresh, max_age=settings.jwt_refresh_ttl_days * 86400, **common)
    response.set_cookie(ACCESS_COOKIE, access, max_age=settings.jwt_access_ttl_minutes * 60, **common)


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(REFRESH_COOKIE, path="/")
    response.delete_cookie(ACCESS_COOKIE, path="/")


@router.post("/register", response_model=UserOut, status_code=201)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    _: None = Depends(rate_limit),
) -> User:
    user, verify_token = auth_service.register_user(
        db, email=payload.email, password=payload.password, full_name=payload.full_name
    )
    record_audit(
        db,
        action="user.register",
        actor_id=user.id,
        actor_email=user.email,
        ip_address=client_ip(request),
    )
    db.commit()
    # In DEMO/dev we return the verification token so email flows are testable
    # without an SMTP server. Production sends it by email and never returns it.
    if not settings.is_production:
        response.headers["X-Demo-Verify-Token"] = verify_token
        log.info("email_verification_demo_token", email=user.email)
    db.refresh(user)
    return user


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    _: None = Depends(rate_limit),
) -> TokenResponse:
    user = auth_service.authenticate(db, email=payload.email, password=payload.password, totp=payload.totp)
    access, refresh, _session = auth_service.issue_tokens(
        db, user, user_agent=request.headers.get("user-agent", ""), ip=client_ip(request)
    )
    record_audit(
        db,
        action="user.login",
        actor_id=user.id,
        actor_email=user.email,
        ip_address=client_ip(request),
    )
    db.commit()
    _set_auth_cookies(response, access, refresh)
    return TokenResponse(access_token=access, expires_in=settings.jwt_access_ttl_minutes * 60)


@router.post("/refresh", response_model=TokenResponse)
def refresh(request: Request, response: Response, db: Session = Depends(get_db)) -> TokenResponse:
    raw = request.cookies.get(REFRESH_COOKIE)
    if not raw:
        raise AuthError("No refresh token.")
    access, new_refresh, _session = auth_service.rotate_refresh(
        db, raw, user_agent=request.headers.get("user-agent", ""), ip=client_ip(request)
    )
    db.commit()
    _set_auth_cookies(response, access, new_refresh)
    return TokenResponse(access_token=access, expires_in=settings.jwt_access_ttl_minutes * 60)


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    raw = request.cookies.get(REFRESH_COOKIE)
    if raw:
        from app.core.security import REFRESH_TOKEN, decode_token

        try:
            payload = decode_token(raw, expected_type=REFRESH_TOKEN)
            from sqlalchemy import select

            from app.models.user import UserSession

            session = db.scalar(select(UserSession).where(UserSession.refresh_jti == payload.get("jti")))
            if session and session.user_id == user.id:
                auth_service.revoke_session(db, user, session.id)
        except Exception:
            pass
    record_audit(db, action="user.logout", actor_id=user.id, actor_email=user.email)
    db.commit()
    _clear_auth_cookies(response)
    return {"status": "logged_out"}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> User:
    return user


@router.get("/sessions", response_model=list[SessionOut])
def sessions(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[dict]:
    out = []
    for s in auth_service.list_sessions(db, user):
        out.append(
            {
                "id": s.id,
                "user_agent": s.user_agent,
                "ip_address": s.ip_address,
                "created_at": s.created_at,
                "last_used_at": s.last_used_at,
                "expires_at": s.expires_at,
                "revoked": s.revoked_at is not None,
            }
        )
    return out


@router.delete("/sessions/{session_id}")
def revoke_session(session_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    auth_service.revoke_session(db, user, session_id)
    db.commit()
    return {"status": "revoked"}


@router.post("/verify-email", response_model=UserOut)
def verify_email(payload: VerifyEmailRequest, db: Session = Depends(get_db)) -> User:
    user = auth_service.verify_email(db, payload.token)
    db.commit()
    db.refresh(user)
    return user


@router.post("/password-reset/request")
def password_reset_request(
    payload: PasswordResetRequest,
    response: Response,
    db: Session = Depends(get_db),
    _: None = Depends(rate_limit),
) -> dict:
    token = auth_service.create_password_reset(db, payload.email)
    db.commit()
    if token and not settings.is_production:
        response.headers["X-Demo-Reset-Token"] = token
    # Always return 200 so account existence is not leaked.
    return {"status": "if_the_account_exists_an_email_was_sent"}


@router.post("/password-reset/confirm", response_model=UserOut)
def password_reset_confirm(payload: PasswordResetConfirm, db: Session = Depends(get_db)) -> User:
    user = auth_service.confirm_password_reset(db, payload.token, payload.new_password)
    db.commit()
    db.refresh(user)
    return user


@router.post("/mfa/setup", response_model=MfaSetupResponse)
def mfa_setup(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MfaSetupResponse:
    secret, uri = auth_service.begin_mfa_setup(db, user)
    db.commit()
    return MfaSetupResponse(secret=secret, otpauth_url=uri)


@router.post("/mfa/confirm", response_model=UserOut)
def mfa_confirm(
    payload: MfaVerifyRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> User:
    auth_service.confirm_mfa(db, user, payload.code)
    db.commit()
    db.refresh(user)
    return user


@router.post("/mfa/disable", response_model=UserOut)
def mfa_disable(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> User:
    auth_service.disable_mfa(db, user)
    db.commit()
    db.refresh(user)
    return user


@router.get("/export")
def export_data(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    return auth_service.export_user_data(db, user)


@router.delete("/account")
def delete_account(
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    auth_service.delete_account(db, user)
    record_audit(db, action="user.delete_account", actor_id=user.id, actor_email=user.email)
    db.commit()
    _clear_auth_cookies(response)
    return {"status": "account_deactivated"}


@router.put("/suitability", response_model=UserOut)
def update_suitability(
    payload: SuitabilityProfile,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> User:
    if user.preferences is None:
        from app.models.user import UserPreference

        user.preferences = UserPreference(user_id=user.id)
    user.preferences.suitability = payload.model_dump()
    db.commit()
    db.refresh(user)
    return user

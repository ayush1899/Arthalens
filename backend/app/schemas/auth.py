"""Auth and user Pydantic schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    full_name: str = Field(default="", max_length=120)

    @field_validator("password")
    @classmethod
    def _strength(cls, v: str) -> str:
        if v.lower() == v or v.upper() == v or not any(c.isdigit() for c in v):
            raise ValueError("Password must contain upper and lower case letters and at least one digit.")
        return v


class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    totp: str | None = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class UserOut(BaseModel):
    id: str
    email: EmailStr
    full_name: str
    roles: list[str]
    is_email_verified: bool
    mfa_enabled: bool
    created_at: datetime

    model_config = {"from_attributes": True}

    @field_validator("roles", mode="before")
    @classmethod
    def _role_names(cls, v: object) -> list[str]:
        if not isinstance(v, list | tuple | set):
            return []
        out: list[str] = []
        for item in v:
            out.append(item.name if hasattr(item, "name") else str(item))
        return sorted(out)


class SessionOut(BaseModel):
    id: str
    user_agent: str
    ip_address: str
    created_at: datetime
    last_used_at: datetime | None
    expires_at: datetime
    revoked: bool

    model_config = {"from_attributes": True}


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirm(BaseModel):
    token: str
    new_password: str = Field(min_length=10, max_length=128)


class VerifyEmailRequest(BaseModel):
    token: str


class MfaSetupResponse(BaseModel):
    secret: str
    otpauth_url: str


class MfaVerifyRequest(BaseModel):
    code: str


class SuitabilityProfile(BaseModel):
    """Collected before any personalised guidance; advice stays feature-flagged off."""

    investment_horizon: str | None = None  # short|medium|long
    financial_goal: str | None = None
    risk_tolerance: str | None = None  # low|medium|high
    loss_capacity: str | None = None
    liquidity_need: str | None = None
    existing_exposure: str | None = None
    experience_level: str | None = None  # beginner|intermediate|advanced
    age_range: str | None = None
    emergency_fund: bool | None = None
    consent: bool = False

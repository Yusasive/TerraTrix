from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

OrgType = Literal["mfb", "commercial_bank", "insurer", "dfi", "aggregator", "other"]
Role = Literal["owner", "admin", "risk_manager", "credit_officer", "developer", "viewer"]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SignupIn(_In):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)
    name: str = Field(min_length=1, max_length=120)
    organization_name: str = Field(min_length=2, max_length=120)
    organization_type: OrgType


class TokenIn(_In):
    token: str = Field(min_length=10, max_length=200)


class LoginIn(_In):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)
    organization_id: str | None = None


class RefreshIn(_In):
    refresh_token: str = Field(min_length=10, max_length=200)


class PasswordResetRequestIn(_In):
    email: EmailStr


class PasswordResetConfirmIn(_In):
    token: str = Field(min_length=10, max_length=200)
    password: str = Field(min_length=1, max_length=256)


class AcceptedOut(BaseModel):
    status: Literal["accepted"] = "accepted"
    message: str


class MembershipOut(BaseModel):
    organization_id: str
    organization_name: str
    role: Role


class UserOut(BaseModel):
    id: str
    email: str
    name: str


class SessionOut(BaseModel):
    access_token: str
    token_type: Literal["Bearer"] = "Bearer"  # noqa: S105 - the OAuth token type name
    expires_in: int
    refresh_token: str
    refresh_expires_in: int
    user: UserOut
    organization: MembershipOut


class MeOut(BaseModel):
    user: UserOut
    organization: MembershipOut
    memberships: list[MembershipOut]

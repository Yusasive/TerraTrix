"""Dashboard authentication endpoints (internal API, ARCHITECTURE §12.3).

Called by the dashboard's server (BFF), never by browser JavaScript: tokens in
these responses are turned into httpOnly cookies there.
"""

from __future__ import annotations

from typing import Annotated

import jwt
from fastapi import APIRouter, Depends, Header, Request, status

from app.core.errors import ErrorCode, ProblemError
from app.modules.identity.schemas import (
    AcceptedOut,
    LoginIn,
    MeOut,
    PasswordResetConfirmIn,
    PasswordResetRequestIn,
    RefreshIn,
    SessionOut,
    SignupIn,
    TokenIn,
)
from app.modules.identity.service import IdentityService
from app.modules.identity.tokens import AccessClaims, decode_access_token

router = APIRouter(prefix="/api/v1", tags=["auth"])


def get_identity(request: Request) -> IdentityService:
    service: IdentityService = request.app.state.identity
    return service


Identity = Annotated[IdentityService, Depends(get_identity)]


def current_claims(
    request: Request, authorization: Annotated[str | None, Header()] = None
) -> AccessClaims:
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise ProblemError(ErrorCode.UNAUTHENTICATED, "Sign in to continue.")
    service = get_identity(request)
    try:
        return decode_access_token(service.keys, service.settings, token)
    except jwt.PyJWTError as exc:
        raise ProblemError(
            ErrorCode.UNAUTHENTICATED, "The session has expired. Sign in again."
        ) from exc


CurrentClaims = Annotated[AccessClaims, Depends(current_claims)]


@router.post("/auth/signup", response_model=AcceptedOut, status_code=status.HTTP_202_ACCEPTED)
async def signup(body: SignupIn, identity: Identity) -> AcceptedOut:
    await identity.signup(body)
    return AcceptedOut(message="Check your email to confirm your address.")


@router.post("/auth/verify-email", status_code=status.HTTP_204_NO_CONTENT)
async def verify_email(body: TokenIn, identity: Identity) -> None:
    await identity.verify_email(body.token)


@router.post("/auth/login", response_model=SessionOut)
async def login(body: LoginIn, request: Request, identity: Identity) -> SessionOut:
    client_ip = request.client.host if request.client else "unknown"
    return await identity.login(body, client_ip)


@router.post("/auth/refresh", response_model=SessionOut)
async def refresh(body: RefreshIn, identity: Identity) -> SessionOut:
    return await identity.refresh(body.refresh_token)


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(body: RefreshIn, identity: Identity) -> None:
    await identity.logout(body.refresh_token)


@router.post(
    "/auth/password-reset/request", response_model=AcceptedOut, status_code=status.HTTP_202_ACCEPTED
)
async def request_password_reset(body: PasswordResetRequestIn, identity: Identity) -> AcceptedOut:
    await identity.request_password_reset(body.email)
    return AcceptedOut(message="If an account exists for this email, we have sent a reset link.")


@router.post("/auth/password-reset/confirm", status_code=status.HTTP_204_NO_CONTENT)
async def confirm_password_reset(body: PasswordResetConfirmIn, identity: Identity) -> None:
    await identity.reset_password(body)


@router.get("/me", response_model=MeOut, tags=["account"])
async def me(claims: CurrentClaims, identity: Identity) -> MeOut:
    return await identity.me(claims)

"""API key management (dashboard, user JWT) and the shared caller dependencies."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import asdict
from typing import Annotated

import jwt
from fastapi import APIRouter, Depends, Header, Request, Response, status

from app.core.errors import ErrorCode, ProblemError
from app.modules.access.keys import looks_like_key
from app.modules.access.schemas import ApiKeyCreatedOut, ApiKeyCreateIn, ApiKeyListOut, ApiKeyOut
from app.modules.access.service import (
    DEFAULT_SCOPES,
    KEY_ADMIN_ROLES,
    KEY_TEST_ONLY_ROLES,
    ROLE_SCOPES,
    AccessService,
    Principal,
)
from app.modules.identity.router import CurrentClaims, get_identity
from app.modules.identity.tokens import decode_access_token

router = APIRouter(prefix="/api/v1", tags=["api-keys"])


def get_access(request: Request) -> AccessService:
    service: AccessService = request.app.state.access
    return service


Access = Annotated[AccessService, Depends(get_access)]


def _check_host(request: Request, environment: str) -> None:
    settings = get_identity(request).settings
    hosts = settings.live_api_hosts if environment == "live" else settings.sandbox_api_hosts
    if not (settings.live_api_hosts or settings.sandbox_api_hosts):
        return
    host = (request.headers.get("host") or "").split(":")[0].lower()
    if host not in hosts:
        where = "api.terratrix.io" if environment == "live" else "sandbox.api.terratrix.io"
        raise ProblemError(
            ErrorCode.INVALID_API_KEY, f"{environment.capitalize()} keys must be used with {where}."
        )


async def authenticate(
    request: Request, response: Response, authorization: Annotated[str | None, Header()] = None
) -> Principal:
    """API key (`tt_live_…`, `tt_test_…`) or a dashboard user's access token."""
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise ProblemError(
            ErrorCode.UNAUTHENTICATED,
            "Send an API key: Authorization: Bearer tt_live_... or tt_test_...",
        )
    access = get_access(request)
    environment = looks_like_key(token)
    if environment is not None:
        _check_host(request, environment)
        principal = await access.authenticate_key(token)
        for name, value in (await access.rate_limit(principal)).items():
            response.headers[name] = value
        return principal
    identity = get_identity(request)
    try:
        claims = decode_access_token(identity.keys, identity.settings, token)
    except jwt.PyJWTError as exc:
        raise ProblemError(
            ErrorCode.INVALID_API_KEY, "The API key or access token is invalid."
        ) from exc
    return Principal(
        org_id=claims.org_id,
        livemode=True,
        scopes=ROLE_SCOPES.get(claims.role, frozenset()),
        user_id=claims.user_id,
        role=claims.role,
    )


Caller = Annotated[Principal, Depends(authenticate)]


def require_scope(scope: str) -> Callable[[Principal], Awaitable[Principal]]:
    async def check(principal: Caller) -> Principal:
        if scope not in principal.scopes:
            raise ProblemError(ErrorCode.INSUFFICIENT_SCOPE, f"This requires the {scope} scope.")
        return principal

    return check


def _can_see_keys(role: str) -> None:
    if role not in KEY_ADMIN_ROLES | KEY_TEST_ONLY_ROLES:
        raise ProblemError(ErrorCode.FORBIDDEN, "Your role cannot manage API keys.")


@router.get("/api-keys", response_model=ApiKeyListOut)
async def list_keys(claims: CurrentClaims, access: Access) -> ApiKeyListOut:
    _can_see_keys(claims.role)
    keys = await access.list(claims.org_id)
    return ApiKeyListOut(data=[ApiKeyOut(**asdict(k)) for k in keys])


@router.post("/api-keys", response_model=ApiKeyCreatedOut, status_code=status.HTTP_201_CREATED)
async def create_key(
    body: ApiKeyCreateIn, claims: CurrentClaims, access: Access
) -> ApiKeyCreatedOut:
    record, full_key = await access.create(
        claims.org_id,
        claims.user_id,
        claims.role,
        body.label,
        body.environment,
        list(body.scopes or DEFAULT_SCOPES),
    )
    return ApiKeyCreatedOut(**asdict(record), key=full_key)


@router.delete("/api-keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_key(key_id: str, claims: CurrentClaims, access: Access) -> None:
    await access.revoke(claims.org_id, claims.role, key_id)

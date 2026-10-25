"""API key management and request authentication (ARCHITECTURE §12.1, §12.4)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime

import structlog
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import scoped_transaction, tenant_transaction
from app.core.errors import ErrorCode, ProblemError
from app.core.ids import IdPrefix, new_id
from app.modules.access.keys import Environment, generate_key, key_hash
from app.modules.access.limits import SANDBOX_RPM, QuotaCounter, TokenBucket, plan_limits

log = structlog.get_logger(__name__)

ALL_SCOPES = ("reports:write", "reports:read", "batch:write", "usage:read")
DEFAULT_SCOPES = ("reports:write", "reports:read", "batch:write")
CACHE_TTL_S = 300  # revocation also deletes the entry, so it takes effect at once
MISS_TTL_S = 60

# Who may manage which keys (ARCHITECTURE §12.2).
KEY_ADMIN_ROLES = frozenset({"owner", "admin"})
KEY_TEST_ONLY_ROLES = frozenset({"developer"})

# Scopes a signed-in user has, by role (ARCHITECTURE §12.2).
ROLE_SCOPES: dict[str, frozenset[str]] = {
    "owner": frozenset(ALL_SCOPES),
    "admin": frozenset(ALL_SCOPES),
    "risk_manager": frozenset(ALL_SCOPES),
    "credit_officer": frozenset({"reports:write", "reports:read", "batch:write"}),
    "developer": frozenset(ALL_SCOPES),
    "viewer": frozenset({"reports:read"}),
}


@dataclass(frozen=True)
class Principal:
    """The caller of a request: a signed-in user or an API key, acting for one organization."""

    org_id: str
    livemode: bool
    scopes: frozenset[str]
    plan: str = "pilot"
    monthly_quota: int | None = None
    key_id: str | None = None
    user_id: str | None = None
    role: str | None = None


@dataclass(frozen=True)
class ApiKeyRecord:
    id: str
    label: str
    environment: Environment
    prefix: str
    scopes: list[str]
    created_at: datetime
    last_used_at: datetime | None
    revoked_at: datetime | None


def _cache_key(digest: bytes) -> str:
    return f"apikey:{digest.hex()}"


@dataclass
class AccessService:
    sessions: async_sessionmaker[AsyncSession]
    redis: Redis
    bucket: TokenBucket
    quota: QuotaCounter

    # --- management (signed-in users) ----------------------------------------------

    @staticmethod
    def _check_can_manage(role: str, environment: str) -> None:
        if role in KEY_ADMIN_ROLES:
            return
        if role in KEY_TEST_ONLY_ROLES and environment == "test":
            return
        raise ProblemError(
            ErrorCode.FORBIDDEN,
            "Your role cannot manage these API keys."
            if role not in KEY_TEST_ONLY_ROLES
            else "Developers can manage test keys only. Ask an admin for a live key.",
        )

    async def create(
        self,
        org_id: str,
        user_id: str,
        role: str,
        label: str,
        environment: Environment,
        scopes: list[str],
    ) -> tuple[ApiKeyRecord, str]:
        self._check_can_manage(role, environment)
        scopes = sorted(set(scopes))
        full_key, prefix, digest = generate_key(environment)
        key_id = new_id(IdPrefix.API_KEY)
        try:
            async with tenant_transaction(self.sessions, org_id) as session:
                row = (
                    await session.execute(
                        text(
                            "INSERT INTO tenant.api_keys "
                            "(id, org_id, label, environment, prefix, key_hash, scopes, created_by) "
                            "VALUES (:id, :o, :l, :e, :p, :h, :s, :u) "
                            "RETURNING created_at"
                        ),
                        {
                            "id": key_id,
                            "o": org_id,
                            "l": label,
                            "e": environment,
                            "p": prefix,
                            "h": digest,
                            "s": scopes,
                            "u": user_id,
                        },
                    )
                ).one()
        except IntegrityError as exc:
            if "signed DPA" in str(exc.orig):
                raise ProblemError(
                    ErrorCode.DPA_REQUIRED,
                    "Live keys are available once your organization's data processing agreement "
                    "is signed. Use a test key until then.",
                ) from exc
            raise
        log.info("apikey.created", key_id=key_id, org_id=org_id, environment=environment)
        record = ApiKeyRecord(
            id=key_id,
            label=label,
            environment=environment,
            prefix=prefix,
            scopes=scopes,
            created_at=row.created_at,
            last_used_at=None,
            revoked_at=None,
        )
        return record, full_key

    async def list(self, org_id: str) -> list[ApiKeyRecord]:
        async with tenant_transaction(self.sessions, org_id) as session:
            rows = await session.execute(
                text(
                    "SELECT id, label, environment, prefix, scopes, created_at, last_used_at, revoked_at "
                    "FROM tenant.api_keys ORDER BY revoked_at IS NOT NULL, created_at DESC"
                )
            )
            return [ApiKeyRecord(**r._mapping) for r in rows]

    async def revoke(self, org_id: str, role: str, key_id: str) -> None:
        async with tenant_transaction(self.sessions, org_id) as session:
            row = (
                await session.execute(
                    text("SELECT environment, key_hash FROM tenant.api_keys WHERE id = :id"),
                    {"id": key_id},
                )
            ).first()
            if row is None:
                raise ProblemError(ErrorCode.NOT_FOUND, "No such API key.")
            self._check_can_manage(role, row.environment)
            await session.execute(
                text(
                    "UPDATE tenant.api_keys SET revoked_at = coalesce(revoked_at, now()) WHERE id = :id"
                ),
                {"id": key_id},
            )
        await self.redis.delete(_cache_key(row.key_hash))
        log.info("apikey.revoked", key_id=key_id, org_id=org_id)

    # --- authentication (API callers) -----------------------------------------------

    async def _lookup(self, digest: bytes) -> dict[str, object] | None:
        cached = await self.redis.get(_cache_key(digest))
        if cached is not None:
            data: dict[str, object] = json.loads(cached)
            return data or None
        # RLS shows the row only to a transaction presenting this key's hash.
        async with scoped_transaction(self.sessions) as session:
            await session.execute(
                text("SELECT set_config('app.api_key_hash', :h, true)"), {"h": digest.hex()}
            )
            key = (
                await session.execute(
                    text(
                        "SELECT id, org_id, environment, scopes, revoked_at "
                        "FROM tenant.api_keys WHERE key_hash = :h"
                    ),
                    {"h": digest},
                )
            ).first()
            org = None
            if key is not None:
                await session.execute(
                    text("SELECT set_config('app.org_id', :o, true)"), {"o": key.org_id}
                )
                org = (
                    await session.execute(
                        text("SELECT plan, monthly_quota FROM tenant.organizations WHERE id = :o"),
                        {"o": key.org_id},
                    )
                ).one()
        info: dict[str, object] = {}
        if key is not None and key.revoked_at is None and org is not None:
            info = {
                "key_id": key.id,
                "org_id": key.org_id,
                "environment": key.environment,
                "scopes": list(key.scopes),
                "plan": org.plan,
                "monthly_quota": org.monthly_quota,
            }
        await self.redis.set(
            _cache_key(digest), json.dumps(info), ex=CACHE_TTL_S if info else MISS_TTL_S
        )
        return info or None

    async def authenticate_key(self, presented: str) -> Principal:
        digest = key_hash(presented)
        info = await self._lookup(digest)
        if info is None:
            raise ProblemError(
                ErrorCode.INVALID_API_KEY, "The API key is invalid or has been revoked."
            )
        key_id, org_id = str(info["key_id"]), str(info["org_id"])
        # Record use at most once a minute per key, to avoid a write per request.
        if await self.redis.set(f"apikey:used:{key_id}", "1", ex=60, nx=True):
            async with tenant_transaction(self.sessions, org_id) as session:
                await session.execute(
                    text("UPDATE tenant.api_keys SET last_used_at = now() WHERE id = :id"),
                    {"id": key_id},
                )
        quota = info["monthly_quota"]
        return Principal(
            org_id=org_id,
            livemode=info["environment"] == "live",
            scopes=frozenset(str(s) for s in info["scopes"]),  # type: ignore[attr-defined]
            plan=str(info["plan"]),
            monthly_quota=int(quota) if isinstance(quota, int) else None,
            key_id=key_id,
        )

    async def rate_limit(self, principal: Principal) -> dict[str, str]:
        """Take one request from the key's bucket. Returns RateLimit-* headers or raises 429."""
        if principal.key_id is None:
            return {}
        per_minute = (
            plan_limits(principal.plan, principal.monthly_quota)[0]
            if principal.livemode
            else SANDBOX_RPM
        )
        decision = await self.bucket.take(principal.key_id, per_minute)
        if not decision.allowed:
            raise ProblemError(
                ErrorCode.RATE_LIMITED,
                f"Rate limit of {per_minute} requests per minute exceeded for this key.",
                headers=decision.headers(),
            )
        return decision.headers()

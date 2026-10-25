"""Per-key rate limits (Redis token bucket) and monthly report quotas (TRD §20.6, FR-4.2)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime

from redis.asyncio import Redis

# Requests per minute per key, and reports per month per organization (None: no cap).
SANDBOX_RPM = 60
PLAN_LIMITS: dict[str, tuple[int, int | None]] = {
    "pilot": (120, 1000),
    "pay_per_report": (120, None),
    "portfolio": (300, None),
    "enterprise": (600, None),
}


def plan_limits(plan: str, monthly_quota: int | None) -> tuple[int, int | None]:
    """(requests per minute, reports per month); an organization's own quota wins."""
    rpm, quota = PLAN_LIMITS.get(plan, PLAN_LIMITS["pilot"])
    return rpm, monthly_quota if monthly_quota is not None else quota


# Refill continuously at capacity/60 tokens per second; the Redis clock avoids skew
# between API containers.
_BUCKET = """
local cap = tonumber(ARGV[1])
local rate = tonumber(ARGV[2])
local t = redis.call('TIME')
local now = tonumber(t[1]) * 1000 + math.floor(tonumber(t[2]) / 1000)
local b = redis.call('HMGET', KEYS[1], 'tokens', 'ts')
local tokens = tonumber(b[1]) or cap
local ts = tonumber(b[2]) or now
tokens = math.min(cap, tokens + (now - ts) / 1000 * rate)
local allowed = 0
if tokens >= 1 then
  tokens = tokens - 1
  allowed = 1
end
redis.call('HSET', KEYS[1], 'tokens', tostring(tokens), 'ts', now)
redis.call('PEXPIRE', KEYS[1], math.ceil(cap / rate * 1000) + 1000)
return {allowed, tostring(tokens)}
"""


@dataclass(frozen=True)
class RateDecision:
    allowed: bool
    limit: int
    remaining: int
    reset_seconds: int  # until the bucket is full again
    retry_after: int  # until one request is allowed (0 if allowed)

    def headers(self) -> dict[str, str]:
        h = {
            "RateLimit-Limit": str(self.limit),
            "RateLimit-Remaining": str(self.remaining),
            "RateLimit-Reset": str(self.reset_seconds),
        }
        if not self.allowed:
            h["Retry-After"] = str(self.retry_after)
        return h


class TokenBucket:
    def __init__(self, redis: Redis) -> None:
        self.redis = redis
        self._script = redis.register_script(_BUCKET)

    async def take(self, key_id: str, per_minute: int) -> RateDecision:
        rate = per_minute / 60.0
        allowed, tokens_s = await self._script(keys=[f"rl:{key_id}"], args=[per_minute, rate])
        tokens = float(tokens_s)
        return RateDecision(
            allowed=bool(allowed),
            limit=per_minute,
            remaining=max(int(tokens), 0),
            reset_seconds=math.ceil((per_minute - tokens) / rate),
            retry_after=0 if allowed else max(math.ceil((1 - tokens) / rate), 1),
        )


class QuotaCounter:
    """Reports per organization per calendar month (UTC). Test-mode reports are not counted."""

    def __init__(self, redis: Redis) -> None:
        self.redis = redis

    @staticmethod
    def _key(org_id: str, now: datetime) -> str:
        return f"quota:{org_id}:{now:%Y%m}"

    async def consume(self, org_id: str, quota: int | None, *, now: datetime | None = None) -> bool:
        """Count one report. False (and nothing counted) if the month's quota is used up."""
        moment = now or datetime.now(UTC)
        key = self._key(org_id, moment)
        used = await self.redis.incr(key)
        if used == 1:
            await self.redis.expire(key, 40 * 24 * 3600)
        if quota is not None and used > quota:
            await self.redis.decr(key)
            return False
        return True

    async def release(self, org_id: str, *, now: datetime | None = None) -> None:
        """Give back one unit, when a counted report could not be saved."""
        await self.redis.decr(self._key(org_id, now or datetime.now(UTC)))

    async def used(self, org_id: str, *, now: datetime | None = None) -> int:
        value = await self.redis.get(self._key(org_id, now or datetime.now(UTC)))
        return int(value or 0)

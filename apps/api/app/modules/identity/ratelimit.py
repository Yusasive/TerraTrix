"""Fixed-window attempt counters in Redis (login and password-reset throttling)."""

from __future__ import annotations

import hashlib

from redis.asyncio import Redis


class AttemptLimiter:
    def __init__(self, redis: Redis, prefix: str = "rl") -> None:
        self.redis = redis
        self.prefix = prefix

    def _key(self, scope: str, subject: str) -> str:
        # Hash the subject: keys must not hold email addresses or IPs in clear.
        digest = hashlib.sha256(subject.lower().encode()).hexdigest()[:32]
        return f"{self.prefix}:{scope}:{digest}"

    async def hit(self, scope: str, subject: str, *, limit: int, window_seconds: int) -> int | None:
        """Count one attempt. Returns seconds to wait if over the limit, else None."""
        key = self._key(scope, subject)
        count = await self.redis.incr(key)
        if count == 1:
            await self.redis.expire(key, window_seconds)
        if count > limit:
            ttl = await self.redis.ttl(key)
            return max(int(ttl), 1)
        return None

    async def reset(self, scope: str, subject: str) -> None:
        await self.redis.delete(self._key(scope, subject))

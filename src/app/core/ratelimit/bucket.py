from dataclasses import dataclass
from math import ceil

from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

from app.core.errors.exceptions import RateLimitedError


@dataclass
class BucketPolicy:
    capacity: int
    refill_per_sec: float


_SQL = text("""
INSERT INTO rate_limit_buckets (id, bucket_key, tokens, last_refill, capacity, refill_per_sec)
VALUES (gen_random_uuid(), :k, :cap - 1, now(), :cap, :rps)
ON CONFLICT (bucket_key) DO UPDATE
   SET tokens = LEAST(
                  EXCLUDED.capacity::double precision,
                  rate_limit_buckets.tokens
                  + EXTRACT(EPOCH FROM (now() - rate_limit_buckets.last_refill)) * rate_limit_buckets.refill_per_sec
                ) - 1,
       last_refill = now(),
       capacity = EXCLUDED.capacity,
       refill_per_sec = EXCLUDED.refill_per_sec
   WHERE rate_limit_buckets.tokens
         + EXTRACT(EPOCH FROM (now() - rate_limit_buckets.last_refill)) * rate_limit_buckets.refill_per_sec >= 1
RETURNING tokens, capacity, refill_per_sec
""")


class TokenBucketLimiter:
    def __init__(self, sm: async_sessionmaker[AsyncSession]) -> None:
        self._sm = sm

    async def take(self, key: str, policy: BucketPolicy) -> None:
        async with self._sm() as s, s.begin():
            res = await s.execute(
                _SQL,
                {"k": key, "cap": policy.capacity, "rps": policy.refill_per_sec},
            )
            row = res.first()
        if row is None:
            raise RateLimitedError(retry_after_seconds=ceil(1 / max(policy.refill_per_sec, 0.0001)))

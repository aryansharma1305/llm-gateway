from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from math import ceil
from time import time
from uuid import uuid4

from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ApiKey, LlmRequest


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    retry_after_seconds: int = 0
    reason: str | None = None


async def check_rate_limit(
    *,
    redis: Redis,
    session: AsyncSession,
    api_key: ApiKey,
) -> RateLimitDecision:
    cost_decision = await _check_daily_cost_limit(session=session, api_key=api_key)
    if not cost_decision.allowed:
        return cost_decision

    minute_decision = await _check_minute_window(redis=redis, api_key=api_key)
    if not minute_decision.allowed:
        return minute_decision

    return await _check_daily_request_limit(redis=redis, api_key=api_key)


async def _check_minute_window(*, redis: Redis, api_key: ApiKey) -> RateLimitDecision:
    now_ms = int(time() * 1000)
    window_start_ms = now_ms - 60_000
    key = f"ratelimit:{api_key.organization_id}:{api_key.id}:minute"
    member = f"{now_ms}:{uuid4().hex}"

    await redis.zremrangebyscore(key, 0, window_start_ms)
    await redis.zadd(key, {member: now_ms})
    await redis.expire(key, 60)
    count = await redis.zcard(key)

    if int(count) <= api_key.requests_per_minute:
        return RateLimitDecision(allowed=True)

    await redis.zrem(key, member)
    oldest = await redis.zrange(key, 0, 0, withscores=True)
    if oldest:
        retry_after = ceil((int(oldest[0][1]) + 60_000 - now_ms) / 1000)
    else:
        retry_after = 60
    return RateLimitDecision(
        allowed=False,
        retry_after_seconds=max(1, retry_after),
        reason="requests_per_minute limit exceeded",
    )


async def _check_daily_request_limit(*, redis: Redis, api_key: ApiKey) -> RateLimitDecision:
    now = datetime.now(UTC)
    expires_in = _seconds_until_next_utc_midnight(now)
    key = f"ratelimit:{api_key.organization_id}:{api_key.id}:day:{now.date().isoformat()}"

    count = int(await redis.incr(key))
    if count == 1:
        await redis.expire(key, expires_in)

    if count <= api_key.requests_per_day:
        return RateLimitDecision(allowed=True)

    return RateLimitDecision(
        allowed=False,
        retry_after_seconds=expires_in,
        reason="requests_per_day limit exceeded",
    )


async def _check_daily_cost_limit(
    *,
    session: AsyncSession,
    api_key: ApiKey,
) -> RateLimitDecision:
    now = datetime.now(UTC)
    start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    spent = await session.scalar(
        select(func.coalesce(func.sum(LlmRequest.estimated_cost_usd), 0)).where(
            LlmRequest.api_key_id == api_key.id,
            LlmRequest.organization_id == api_key.organization_id,
            LlmRequest.created_at >= start_of_day,
            LlmRequest.status == "success",
        )
    )

    if Decimal(str(spent or 0)) < api_key.daily_cost_limit_usd:
        return RateLimitDecision(allowed=True)

    return RateLimitDecision(
        allowed=False,
        retry_after_seconds=_seconds_until_next_utc_midnight(now),
        reason="daily_cost_limit_usd limit exceeded",
    )


def _seconds_until_next_utc_midnight(now: datetime) -> int:
    tomorrow = (now + timedelta(days=1)).date()
    next_midnight = datetime.combine(tomorrow, datetime.min.time(), tzinfo=UTC)
    return max(1, ceil((next_midnight - now).total_seconds()))

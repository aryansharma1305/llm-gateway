from fastapi import Depends, HTTPException, Response, status
from redis.exceptions import RedisError
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ApiKey
from app.db.session import get_db_session
from app.redis_client import get_redis
from app.services.rate_limit import check_rate_limit


async def enforce_rate_limit(
    response: Response,
    api_key: ApiKey,
    session: AsyncSession = Depends(get_db_session),
    redis: Redis = Depends(get_redis),
) -> None:
    try:
        decision = await check_rate_limit(redis=redis, session=session, api_key=api_key)
    except RedisError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Rate limit store unavailable",
        ) from exc

    if decision.allowed:
        response.headers["X-RateLimit-Limit-Minute"] = str(api_key.requests_per_minute)
        response.headers["X-RateLimit-Limit-Day"] = str(api_key.requests_per_day)
        return

    raise HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail=decision.reason or "Rate limit exceeded",
        headers={"Retry-After": str(decision.retry_after_seconds)},
    )

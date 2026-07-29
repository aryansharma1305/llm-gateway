from fastapi import Depends, Request
from redis.asyncio import Redis

from app.redis_client import get_redis
from app.security_controls import client_ip, enforce_rate_limit


async def enforce_management_rate_limit(
    request: Request,
    redis: Redis = Depends(get_redis),
) -> None:
    path = request.url.path
    if path.endswith("/test"):
        scope, limit, window = "provider-test", 20, 60
    elif "export" in path:
        scope, limit, window = "export", 10, 300
    else:
        scope, limit, window = "management", 300, 60
    await enforce_rate_limit(
        redis,
        scope=scope,
        identity=client_ip(request),
        limit=limit,
        window_seconds=window,
    )

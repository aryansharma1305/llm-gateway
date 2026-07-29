import ipaddress
from hashlib import sha256

from fastapi import HTTPException, Request, status
from redis.asyncio import Redis

from app.config import get_settings


def client_ip(request: Request) -> str:
    direct = request.client.host if request.client else "unknown"
    trusted = is_trusted_proxy(direct)
    if trusted:
        forwarded = request.headers.get("x-forwarded-for", "").split(",", 1)[0].strip()
        if forwarded:
            try:
                return str(ipaddress.ip_address(forwarded))
            except ValueError:
                pass
    return direct


def is_trusted_proxy(address: str) -> bool:
    try:
        direct_ip = ipaddress.ip_address(address)
        return any(
            direct_ip in ipaddress.ip_network(network, strict=False)
            for network in get_settings().trusted_proxy_networks
        )
    except ValueError:
        return False


async def enforce_rate_limit(
    redis: Redis,
    *,
    scope: str,
    identity: str,
    limit: int,
    window_seconds: int,
) -> None:
    identity_hash = sha256(identity.encode("utf-8")).hexdigest()[:24]
    key = f"security-rate:{scope}:{identity_hash}"
    count = await redis.incr(key)
    if count == 1:
        await redis.expire(key, window_seconds)
    if count > limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Try again later.",
            headers={"Retry-After": str(window_seconds)},
        )

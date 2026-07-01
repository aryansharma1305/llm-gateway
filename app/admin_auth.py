from hashlib import sha256
from hmac import compare_digest

from fastapi import HTTPException, Request, status

from app.config import get_settings


def _hash_secret(value: str) -> str:
    return sha256(value.encode("utf-8")).hexdigest()


async def require_admin_api_key(request: Request) -> None:
    authorization = request.headers.get("Authorization", "")
    scheme, _, raw_key = authorization.partition(" ")
    configured_key = get_settings().admin_api_key

    if scheme.lower() != "bearer" or not raw_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid admin Authorization header",
        )

    if not compare_digest(_hash_secret(raw_key), _hash_secret(configured_key)):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unknown admin API key",
        )

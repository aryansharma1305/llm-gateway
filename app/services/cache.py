import json
import logging
from hashlib import sha256

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.schemas import ChatCompletionRequest, ChatCompletionResponse

logger = logging.getLogger(__name__)


def build_cache_key(payload: ChatCompletionRequest) -> str:
    normalized = payload.model_dump(
        include={"model", "messages", "temperature", "top_p", "max_tokens"},
        mode="json",
    )
    encoded = json.dumps(normalized, sort_keys=True, separators=(",", ":"))
    return f"cache:chat:{sha256(encoded.encode('utf-8')).hexdigest()}"


async def get_cached_response(
    *,
    redis: Redis,
    cache_key: str,
) -> ChatCompletionResponse | None:
    try:
        cached = await redis.get(cache_key)
    except RedisError:
        logger.warning("Cache read failed", exc_info=True)
        return None

    if not cached:
        return None

    try:
        return ChatCompletionResponse.model_validate_json(cached)
    except ValueError:
        logger.warning("Invalid cached chat completion response", exc_info=True)
        return None


async def set_cached_response(
    *,
    redis: Redis,
    cache_key: str,
    response: ChatCompletionResponse,
    ttl_seconds: int,
) -> None:
    try:
        await redis.setex(
            cache_key,
            ttl_seconds,
            response.model_dump_json(),
        )
    except RedisError:
        logger.warning("Cache write failed", exc_info=True)

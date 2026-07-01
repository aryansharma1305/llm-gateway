import os
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
os.environ["BOOTSTRAP_API_KEYS"] = "test-key"
os.environ["ADMIN_API_KEY"] = "test-admin-key"
os.environ["MODEL_CONFIG_PATH"] = "config/models.yaml"
os.environ["REDIS_HEALTH_REQUIRED"] = "false"

from app.main import app  # noqa: E402
from app.redis_client import get_redis  # noqa: E402


class FakeRedis:
    def __init__(self) -> None:
        self.values: dict[str, int] = {}
        self.sorted_sets: dict[str, dict[str, int]] = {}
        self.strings: dict[str, str] = {}

    async def ping(self) -> bool:
        return True

    async def zremrangebyscore(self, key: str, minimum: int, maximum: int) -> int:
        members = self.sorted_sets.setdefault(key, {})
        to_remove = [member for member, score in members.items() if minimum <= score <= maximum]
        for member in to_remove:
            members.pop(member, None)
        return len(to_remove)

    async def zadd(self, key: str, mapping: dict[str, int]) -> int:
        members = self.sorted_sets.setdefault(key, {})
        added = 0
        for member, score in mapping.items():
            if member not in members:
                added += 1
            members[member] = score
        return added

    async def expire(self, key: str, seconds: int) -> bool:
        return True

    async def zcard(self, key: str) -> int:
        return len(self.sorted_sets.setdefault(key, {}))

    async def zrem(self, key: str, member: str) -> int:
        return 1 if self.sorted_sets.setdefault(key, {}).pop(member, None) is not None else 0

    async def zrange(self, key: str, start: int, end: int, withscores: bool = False):
        items = sorted(self.sorted_sets.setdefault(key, {}).items(), key=lambda item: item[1])
        if end == -1:
            sliced = items[start:]
        else:
            sliced = items[start : end + 1]
        if withscores:
            return sliced
        return [member for member, _ in sliced]

    async def incr(self, key: str) -> int:
        self.values[key] = self.values.get(key, 0) + 1
        return self.values[key]

    async def get(self, key: str) -> str | None:
        return self.strings.get(key)

    async def setex(self, key: str, seconds: int, value: str) -> bool:
        self.strings[key] = value
        return True


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    fake_redis = FakeRedis()
    app.dependency_overrides[get_redis] = lambda: fake_redis
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as async_client:
            yield async_client
    app.dependency_overrides.clear()

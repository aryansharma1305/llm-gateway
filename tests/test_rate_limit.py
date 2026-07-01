from decimal import Decimal

from sqlalchemy import select

from app.db.models import ApiKey, Organization
from app.db.session import AsyncSessionLocal, hash_api_key


async def test_chat_completion_enforces_minute_rate_limit(client):
    async with AsyncSessionLocal() as session:
        organization = await session.scalar(select(Organization).where(Organization.slug == "development"))
        session.add(
            ApiKey(
                organization_id=organization.id,
                key_hash=hash_api_key("limited-key"),
                name="limited-key",
                team="test",
                requests_per_minute=1,
                requests_per_day=100,
                daily_cost_limit_usd=Decimal("25.00"),
            )
        )
        await session.commit()

    first = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": "Bearer limited-key"},
        json={
            "model": "fake-fast",
            "messages": [{"role": "user", "content": "first"}],
        },
    )
    second = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": "Bearer limited-key"},
        json={
            "model": "fake-fast",
            "messages": [{"role": "user", "content": "second"}],
        },
    )

    assert first.status_code == 200
    assert second.status_code == 429
    assert second.headers["Retry-After"]
    assert second.json()["detail"] == "requests_per_minute limit exceeded"


async def test_chat_completion_enforces_daily_request_limit(client):
    async with AsyncSessionLocal() as session:
        organization = await session.scalar(select(Organization).where(Organization.slug == "development"))
        session.add(
            ApiKey(
                organization_id=organization.id,
                key_hash=hash_api_key("daily-limited-key"),
                name="daily-limited-key",
                team="test",
                requests_per_minute=100,
                requests_per_day=1,
                daily_cost_limit_usd=Decimal("25.00"),
            )
        )
        await session.commit()

    first = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": "Bearer daily-limited-key"},
        json={
            "model": "fake-fast",
            "messages": [{"role": "user", "content": "first"}],
        },
    )
    second = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": "Bearer daily-limited-key"},
        json={
            "model": "fake-fast",
            "messages": [{"role": "user", "content": "second"}],
        },
    )

    assert first.status_code == 200
    assert second.status_code == 429
    assert second.json()["detail"] == "requests_per_day limit exceeded"


async def test_chat_completion_enforces_daily_cost_limit(client):
    async with AsyncSessionLocal() as session:
        organization = await session.scalar(select(Organization).where(Organization.slug == "development"))
        api_key = ApiKey(
            organization_id=organization.id,
            key_hash=hash_api_key("cost-limited-key"),
            name="cost-limited-key",
            team="test",
            requests_per_minute=100,
            requests_per_day=100,
            daily_cost_limit_usd=Decimal("0.00"),
        )
        session.add(api_key)
        await session.commit()

    response = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": "Bearer cost-limited-key"},
        json={
            "model": "fake-fast",
            "messages": [{"role": "user", "content": "blocked"}],
        },
    )

    assert response.status_code == 429
    assert response.json()["detail"] == "daily_cost_limit_usd limit exceeded"

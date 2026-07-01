from sqlalchemy import select

from app.db.models import LlmRequest, ProviderAttempt
from app.db.session import AsyncSessionLocal


async def test_provider_fallback_returns_success_and_logs_attempts(client):
    response = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": "Bearer test-key", "X-Cache-Mode": "bypass"},
        json={
            "model": "fake-fallback",
            "messages": [{"role": "user", "content": "fallback success"}],
        },
    )

    assert response.status_code == 200
    assert response.headers["X-Fallback-Used"] == "true"
    assert response.json()["model"] == "fake-chat-model"

    async with AsyncSessionLocal() as session:
        request_log = await session.scalar(
            select(LlmRequest)
            .where(LlmRequest.model_alias == "fake-fallback")
            .order_by(LlmRequest.created_at.desc())
        )
        attempts = (
            await session.execute(
                select(ProviderAttempt)
                .where(ProviderAttempt.model_alias == "fake-fallback")
                .order_by(ProviderAttempt.created_at.asc())
            )
        ).scalars().all()

    assert request_log is not None
    assert request_log.provider == "fake"
    assert request_log.fallback_used is True
    assert [attempt.provider for attempt in attempts[-2:]] == ["fake_error", "fake"]
    assert [attempt.status for attempt in attempts[-2:]] == ["error", "success"]


async def test_all_providers_failed_returns_502_and_logs_attempts(client):
    response = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": "Bearer test-key", "X-Cache-Mode": "bypass"},
        json={
            "model": "fake-all-fail",
            "messages": [{"role": "user", "content": "fallback failure"}],
        },
    )

    assert response.status_code == 502
    assert response.json()["detail"] == "All providers failed"

    async with AsyncSessionLocal() as session:
        request_log = await session.scalar(
            select(LlmRequest)
            .where(LlmRequest.model_alias == "fake-all-fail")
            .order_by(LlmRequest.created_at.desc())
        )
        attempts = (
            await session.execute(
                select(ProviderAttempt)
                .where(ProviderAttempt.model_alias == "fake-all-fail")
                .order_by(ProviderAttempt.created_at.asc())
            )
        ).scalars().all()

    assert request_log is not None
    assert request_log.status == "error"
    assert request_log.fallback_used is True
    assert [attempt.status for attempt in attempts[-2:]] == ["error", "error"]

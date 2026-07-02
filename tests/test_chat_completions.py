async def test_chat_completion_returns_openai_shape(client):
    response = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": "Bearer test-key"},
        json={
            "model": "fake-fast",
            "messages": [{"role": "user", "content": "hello gateway"}],
        },
    )

    body = response.json()

    assert response.status_code == 200
    assert response.headers["X-Cache"] == "MISS"
    assert body["object"] == "chat.completion"
    assert body["choices"][0]["message"]["role"] == "assistant"
    assert body["usage"]["total_tokens"] >= 1


async def test_unknown_model_returns_400(client):
    response = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": "Bearer test-key"},
        json={
            "model": "unknown-model",
            "messages": [{"role": "user", "content": "hello"}],
        },
    )

    assert response.status_code == 400
    assert "Unknown model alias" in response.json()["detail"]


from sqlalchemy import select

from app.db.models import LlmRequest, ProviderAttempt
from app.db.session import AsyncSessionLocal


async def test_streaming_returns_openai_compatible_sse_and_logs_usage(client):
    response = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": "Bearer test-key"},
        json={
            "model": "fake-fast",
            "messages": [{"role": "user", "content": "hello"}],
            "stream": True,
        },
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["X-Cache"] == "BYPASS"
    assert "data: " in response.text
    assert '"object":"chat.completion.chunk"' in response.text
    assert "data: [DONE]" in response.text

    async with AsyncSessionLocal() as session:
        request_log = await session.scalar(
            select(LlmRequest)
            .where(LlmRequest.model_alias == "fake-fast")
            .order_by(LlmRequest.created_at.desc())
        )

    assert request_log is not None
    assert request_log.status == "success"
    assert request_log.output_tokens > 0


async def test_streaming_uses_fallback_before_response_starts(client):
    response = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": "Bearer test-key"},
        json={
            "model": "fake-fallback",
            "messages": [{"role": "user", "content": "hello"}],
            "stream": True,
        },
    )

    assert response.status_code == 200
    assert response.headers["X-Fallback-Used"] == "true"
    assert "data: [DONE]" in response.text

    async with AsyncSessionLocal() as session:
        attempts = (
            await session.execute(
                select(ProviderAttempt)
                .where(ProviderAttempt.model_alias == "fake-fallback")
                .order_by(ProviderAttempt.created_at.asc())
            )
        ).scalars().all()

    assert [attempt.status for attempt in attempts[-2:]] == ["error", "success"]


async def test_streaming_returns_502_when_all_providers_fail(client):
    response = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": "Bearer test-key"},
        json={
            "model": "fake-all-fail",
            "messages": [{"role": "user", "content": "hello"}],
            "stream": True,
        },
    )

    assert response.status_code == 502
    assert response.json()["detail"] == "All providers failed"

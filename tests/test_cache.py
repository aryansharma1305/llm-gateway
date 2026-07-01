from app.schemas import ChatCompletionRequest
from app.services.cache import build_cache_key


async def test_repeated_chat_completion_returns_cache_hit(client):
    request_body = {
        "model": "fake-fast",
        "messages": [{"role": "user", "content": "cache this response"}],
        "temperature": 0.2,
    }

    first = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": "Bearer test-key"},
        json=request_body,
    )
    second = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": "Bearer test-key"},
        json=request_body,
    )

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.headers["X-Cache"] == "MISS"
    assert second.headers["X-Cache"] == "HIT"
    assert second.json() == first.json()


async def test_cache_can_be_bypassed(client):
    request_body = {
        "model": "fake-fast",
        "messages": [{"role": "user", "content": "bypass cache"}],
    }

    first = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": "Bearer test-key"},
        json=request_body,
    )
    bypassed = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": "Bearer test-key", "X-Cache-Mode": "bypass"},
        json=request_body,
    )

    assert first.status_code == 200
    assert bypassed.status_code == 200
    assert first.headers["X-Cache"] == "MISS"
    assert bypassed.headers["X-Cache"] == "MISS"
    assert bypassed.json()["id"] != first.json()["id"]


def test_cache_key_ignores_stream_flag():
    base = ChatCompletionRequest.model_validate(
        {
            "model": "fake-fast",
            "messages": [{"role": "user", "content": "same key"}],
            "stream": False,
        }
    )
    streamed = ChatCompletionRequest.model_validate(
        {
            "model": "fake-fast",
            "messages": [{"role": "user", "content": "same key"}],
            "stream": True,
        }
    )

    assert build_cache_key(base) == build_cache_key(streamed)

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


async def test_streaming_is_deferred_for_mvp(client):
    response = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": "Bearer test-key"},
        json={
            "model": "fake-fast",
            "messages": [{"role": "user", "content": "hello"}],
            "stream": True,
        },
    )

    assert response.status_code == 501

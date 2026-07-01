async def test_admin_usage_requires_admin_key(client):
    response = await client.get("/admin/usage")

    assert response.status_code == 401


async def test_admin_usage_returns_aggregates_after_request(client):
    chat_response = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": "Bearer test-key"},
        json={
            "model": "fake-fast",
            "messages": [{"role": "user", "content": "usage aggregate test"}],
        },
    )
    assert chat_response.status_code == 200

    usage_response = await client.get(
        "/admin/usage",
        headers={"Authorization": "Bearer test-admin-key"},
    )

    assert usage_response.status_code == 200
    body = usage_response.json()
    assert body["organization"]["slug"] == "development"
    assert body["totals"]["requests"] >= 1
    assert body["by_team"][0]["team"] == "development"
    assert any(item["model_alias"] == "fake-fast" for item in body["by_model"])
    assert any(item["provider"] == "fake" for item in body["by_provider"])


async def test_admin_rates_returns_seeded_provider_rates(client):
    response = await client.get(
        "/admin/rates",
        headers={"Authorization": "Bearer test-admin-key"},
    )

    assert response.status_code == 200
    rates = response.json()["data"]
    assert any(rate["provider"] == "anthropic" and rate["model"] == "claude-3-haiku-20240307" for rate in rates)
    assert any(rate["provider"] == "gemini" and rate["model"] == "gemini-1.5-flash" for rate in rates)

async def _signup(client, email: str, org_name: str):
    response = await client.post(
        "/auth/signup",
        json={
            "email": email,
            "password": "strong-password",
            "name": email.split("@")[0],
            "organization_name": org_name,
        },
    )
    assert response.status_code == 201
    return response.json()


async def _create_key(
    client,
    organization_id: str,
    token: str,
    *,
    model_allowlist: list[str] | None = None,
    provider_allowlist: list[str] | None = None,
):
    response = await client.post(
        f"/orgs/{organization_id}/api-keys",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "name": "Hardened Key",
            "team": "platform",
            "model_allowlist": model_allowlist or [],
            "provider_allowlist": provider_allowlist or [],
        },
    )
    assert response.status_code == 201
    return response.json()


async def test_api_key_can_be_renamed_and_allowlists_edited(client):
    signup = await _signup(client, "key-edit@example.com", "Key Edit Org")
    token = signup["access_token"]
    organization_id = signup["organizations"][0]["id"]
    created = await _create_key(
        client,
        organization_id,
        token,
        model_allowlist=["fake-fast"],
        provider_allowlist=["fake"],
    )
    api_key_id = created["api_key"]["id"]

    updated = await client.put(
        f"/orgs/{organization_id}/api-keys/{api_key_id}",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "name": "Renamed Production Key",
            "team": "ai-platform",
            "requests_per_minute": 250,
            "requests_per_day": 25000,
            "tokens_per_day": 500000,
            "daily_cost_limit_usd": 125,
            "monthly_cost_limit_usd": 2500,
            "model_allowlist": ["fake-fallback"],
            "provider_allowlist": ["fake"],
            "enabled": True,
        },
    )

    assert updated.status_code == 200
    body = updated.json()["data"]
    assert body["name"] == "Renamed Production Key"
    assert body["team"] == "ai-platform"
    assert body["requests_per_minute"] == 250
    assert body["tokens_per_day"] == 500000
    assert body["model_allowlist"] == ["fake-fallback"]
    assert body["provider_allowlist"] == ["fake"]


async def test_api_key_model_allowlist_blocks_unapproved_model(client):
    signup = await _signup(client, "key-model-allowlist@example.com", "Key Model Allowlist Org")
    token = signup["access_token"]
    organization_id = signup["organizations"][0]["id"]
    created = await _create_key(
        client,
        organization_id,
        token,
        model_allowlist=["fake-fast"],
        provider_allowlist=["fake"],
    )

    allowed = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {created['secret_key']}"},
        json={"model": "fake-fast", "messages": [{"role": "user", "content": "allowed"}]},
    )
    blocked = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {created['secret_key']}"},
        json={"model": "fake-fallback", "messages": [{"role": "user", "content": "blocked"}]},
    )

    assert allowed.status_code == 200
    assert blocked.status_code == 403
    assert blocked.json()["detail"] == "API key is not allowed to use this model."


async def test_api_key_provider_allowlist_filters_fallback_chain(client):
    signup = await _signup(client, "key-provider-filter@example.com", "Key Provider Filter Org")
    token = signup["access_token"]
    organization_id = signup["organizations"][0]["id"]
    created = await _create_key(
        client,
        organization_id,
        token,
        model_allowlist=["fake-fallback"],
        provider_allowlist=["fake"],
    )

    response = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {created['secret_key']}"},
        json={"model": "fake-fallback", "messages": [{"role": "user", "content": "route to allowed fallback"}]},
    )

    assert response.status_code == 200
    assert response.headers["X-Fallback-Used"] == "false"


async def test_api_key_provider_allowlist_blocks_when_no_provider_matches(client):
    signup = await _signup(client, "key-provider-block@example.com", "Key Provider Block Org")
    token = signup["access_token"]
    organization_id = signup["organizations"][0]["id"]
    created = await _create_key(
        client,
        organization_id,
        token,
        model_allowlist=["fake-fast"],
        provider_allowlist=["openai"],
    )

    response = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {created['secret_key']}"},
        json={"model": "fake-fast", "messages": [{"role": "user", "content": "blocked provider"}]},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "API key is not allowed to use any provider for this model."

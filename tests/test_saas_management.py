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


async def test_create_list_and_revoke_api_key(client):
    signup = await _signup(client, "keys-owner@example.com", "Keys Org")
    token = signup["access_token"]
    organization_id = signup["organizations"][0]["id"]

    created = await client.post(
        f"/orgs/{organization_id}/api-keys",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "name": "Production Main",
            "team": "platform",
            "requests_per_minute": 120,
            "requests_per_day": 50_000,
            "daily_cost_limit_usd": 75,
            "monthly_cost_limit_usd": 1500,
            "model_allowlist": ["gpt-4o"],
            "provider_allowlist": ["openai"],
        },
    )

    assert created.status_code == 201
    body = created.json()
    assert body["secret_key"].startswith("gw_live_")
    assert body["api_key"]["name"] == "Production Main"
    assert body["api_key"]["enabled"] is True
    api_key_id = body["api_key"]["id"]

    listed = await client.get(
        f"/orgs/{organization_id}/api-keys",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert listed.status_code == 200
    assert listed.json()["data"][0]["id"] == api_key_id

    revoked = await client.post(
        f"/orgs/{organization_id}/api-keys/{api_key_id}/revoke",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert revoked.status_code == 200
    assert revoked.json()["data"]["enabled"] is False
    assert revoked.json()["data"]["revoked_at"] is not None


async def test_viewer_can_list_but_cannot_create_api_keys(client):
    owner_signup = await _signup(client, "keys-role-owner@example.com", "Keys Role Org")
    owner_token = owner_signup["access_token"]
    organization_id = owner_signup["organizations"][0]["id"]

    invite = await client.post(
        f"/orgs/{organization_id}/invites",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"email": "keys-viewer@example.com", "role": "viewer"},
    )
    viewer = await client.post(
        "/auth/accept-invite",
        json={
            "invite_token": invite.json()["invite_token"],
            "name": "Viewer",
            "password": "viewer-password",
        },
    )
    viewer_token = viewer.json()["access_token"]

    listed = await client.get(
        f"/orgs/{organization_id}/api-keys",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    blocked = await client.post(
        f"/orgs/{organization_id}/api-keys",
        headers={"Authorization": f"Bearer {viewer_token}"},
        json={"name": "Blocked"},
    )

    assert listed.status_code == 200
    assert blocked.status_code == 403


async def test_upsert_and_list_provider_credential(client):
    signup = await _signup(client, "providers-owner@example.com", "Providers Org")
    token = signup["access_token"]
    organization_id = signup["organizations"][0]["id"]

    upserted = await client.put(
        f"/orgs/{organization_id}/provider-credentials/openai",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "provider": "openai",
            "api_key": "sk-test-provider-key",
            "base_url": "https://api.openai.com/v1",
            "enabled": True,
        },
    )

    assert upserted.status_code == 200
    body = upserted.json()["data"]
    assert body["provider"] == "openai"
    assert body["configured"] is True
    assert body["key_hint"] == "sk-...-key"

    listed = await client.get(
        f"/orgs/{organization_id}/provider-credentials",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert listed.status_code == 200
    assert listed.json()["data"][0]["provider"] == "openai"


async def test_provider_path_and_body_must_match(client):
    signup = await _signup(client, "providers-mismatch@example.com", "Providers Mismatch Org")
    token = signup["access_token"]
    organization_id = signup["organizations"][0]["id"]

    response = await client.put(
        f"/orgs/{organization_id}/provider-credentials/openai",
        headers={"Authorization": f"Bearer {token}"},
        json={"provider": "anthropic", "api_key": "sk-test"},
    )

    assert response.status_code == 422

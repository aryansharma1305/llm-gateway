from sqlalchemy import select

from app.db.models import LlmRequest
from app.db.session import AsyncSessionLocal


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


async def _create_key(client, organization_id: str, token: str) -> str:
    response = await client.post(
        f"/orgs/{organization_id}/api-keys",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "Guardrail Test Key", "team": "platform"},
    )
    assert response.status_code == 201
    return response.json()["secret_key"]


async def test_create_list_update_guardrail_policy(client):
    signup = await _signup(client, "guardrails-owner@example.com", "Guardrails Org")
    token = signup["access_token"]
    organization_id = signup["organizations"][0]["id"]

    created = await client.post(
        f"/orgs/{organization_id}/guardrail-policies",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "name": "Safety baseline",
            "enabled": True,
            "block_pii": True,
            "block_secrets": True,
            "blocked_keywords": ["internal-only", "classified"],
            "max_prompt_chars": 2000,
        },
    )
    assert created.status_code == 201
    policy = created.json()["data"]
    assert policy["blocked_keywords"] == ["internal-only", "classified"]

    listed = await client.get(
        f"/orgs/{organization_id}/guardrail-policies",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert listed.status_code == 200
    assert listed.json()["data"][0]["id"] == policy["id"]

    updated = await client.put(
        f"/orgs/{organization_id}/guardrail-policies/{policy['id']}",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "name": "Safety baseline v2",
            "enabled": False,
            "block_pii": False,
            "block_secrets": True,
            "blocked_keywords": ["classified"],
            "max_prompt_chars": 1000,
        },
    )
    assert updated.status_code == 200
    body = updated.json()["data"]
    assert body["name"] == "Safety baseline v2"
    assert body["enabled"] is False
    assert body["blocked_keywords"] == ["classified"]


async def test_viewer_can_list_but_cannot_create_guardrail_policy(client):
    owner_signup = await _signup(client, "guardrails-role-owner@example.com", "Guardrails Role Org")
    owner_token = owner_signup["access_token"]
    organization_id = owner_signup["organizations"][0]["id"]

    invite = await client.post(
        f"/orgs/{organization_id}/invites",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"email": "guardrails-viewer@example.com", "role": "viewer"},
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
        f"/orgs/{organization_id}/guardrail-policies",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    blocked = await client.post(
        f"/orgs/{organization_id}/guardrail-policies",
        headers={"Authorization": f"Bearer {viewer_token}"},
        json={"name": "Blocked"},
    )

    assert listed.status_code == 200
    assert blocked.status_code == 403


async def test_guardrail_policy_blocks_keyword_and_logs_decision(client):
    signup = await _signup(client, "guardrails-block@example.com", "Guardrails Block Org")
    token = signup["access_token"]
    organization_id = signup["organizations"][0]["id"]
    secret_key = await _create_key(client, organization_id, token)

    await client.post(
        f"/orgs/{organization_id}/guardrail-policies",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "Keyword block", "blocked_keywords": ["classified"]},
    )
    response = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {secret_key}"},
        json={
            "model": "fake-fast",
            "messages": [{"role": "user", "content": "Summarize this classified plan"}],
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"]["matched_rule"] == "blocked_keyword"

    async with AsyncSessionLocal() as session:
        request_log = await session.scalar(
            select(LlmRequest)
            .where(LlmRequest.organization_id == organization_id)
            .order_by(LlmRequest.created_at.desc())
        )

    assert request_log is not None
    assert request_log.status == "blocked"
    assert request_log.estimated_cost_usd == 0
    assert "classified" in request_log.redacted_request


async def test_guardrail_policy_blocks_pii_secrets_and_prompt_length(client):
    signup = await _signup(client, "guardrails-rules@example.com", "Guardrails Rules Org")
    token = signup["access_token"]
    organization_id = signup["organizations"][0]["id"]
    secret_key = await _create_key(client, organization_id, token)

    await client.post(
        f"/orgs/{organization_id}/guardrail-policies",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "name": "Strict safety",
            "block_pii": True,
            "block_secrets": True,
            "max_prompt_chars": 30,
        },
    )

    pii = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {secret_key}"},
        json={"model": "fake-fast", "messages": [{"role": "user", "content": "Contact test@example.com"}]},
    )
    secret = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {secret_key}"},
        json={"model": "fake-fast", "messages": [{"role": "user", "content": "sk-abcdefghijklmnopqrstuvwxyz"}]},
    )
    too_long = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {secret_key}"},
        json={
            "model": "fake-fast",
            "messages": [{"role": "user", "content": "This prompt is intentionally longer than thirty chars."}],
        },
    )

    assert pii.status_code == 403
    assert pii.json()["detail"]["matched_rule"] == "pii"
    assert secret.status_code == 403
    assert secret.json()["detail"]["matched_rule"] == "openai_api_key"
    assert too_long.status_code == 403
    assert too_long.json()["detail"]["matched_rule"] == "max_prompt_chars"

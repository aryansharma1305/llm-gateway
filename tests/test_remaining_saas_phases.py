from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select

from app.db.models import ApiKey, LlmRequest, Organization
from app.db.session import AsyncSessionLocal, hash_api_key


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


async def _seed_key_and_request(organization_id: str) -> str:
    raw_key = f"phase-key-{organization_id}"
    async with AsyncSessionLocal() as session:
        api_key = ApiKey(
            organization_id=organization_id,
            key_hash=hash_api_key(raw_key),
            name="Phase Key",
            team="platform",
            prefix="phase",
        )
        session.add(api_key)
        await session.flush()
        session.add(
            LlmRequest(
                organization_id=organization_id,
                api_key_id=api_key.id,
                request_id="req_alert",
                model_alias="fake-fast",
                provider="fake",
                provider_model="fake-chat-model",
                input_tokens=100,
                output_tokens=50,
                estimated_cost_usd=Decimal("1.00"),
                billable_cost_usd=Decimal("5.00"),
                latency_ms=900,
                cache_hit=False,
                fallback_used=False,
                status="error",
                created_at=datetime.now(UTC),
            )
        )
        await session.commit()
    return raw_key


async def _seed_latency_samples(organization_id: str, raw_key: str) -> None:
    async with AsyncSessionLocal() as session:
        api_key = await session.scalar(select(ApiKey).where(ApiKey.key_hash == hash_api_key(raw_key)))
        assert api_key is not None
        for provider, model, latency_ms in (
            ("fake_error", "fake-error-model", 800),
            ("fake", "fake-chat-model", 40),
        ):
            session.add(
                LlmRequest(
                    organization_id=organization_id,
                    api_key_id=api_key.id,
                    request_id=f"req_fastest_{provider}",
                    model_alias="fastest-custom",
                    provider=provider,
                    provider_model=model,
                    input_tokens=100,
                    output_tokens=50,
                    estimated_cost_usd=Decimal("1.00"),
                    billable_cost_usd=Decimal("1.00"),
                    latency_ms=latency_ms,
                    cache_hit=False,
                    fallback_used=False,
                    status="success",
                    created_at=datetime.now(UTC),
                )
            )
        await session.commit()


async def test_alert_policy_evaluates_and_records_event(client):
    signup = await _signup(client, "alerts-phase@example.com", "Alerts Phase Org")
    token = signup["access_token"]
    organization_id = signup["organizations"][0]["id"]
    await _seed_key_and_request(organization_id)

    created = await client.post(
        f"/orgs/{organization_id}/alert-policies",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "name": "Budget spike",
            "metric": "budget",
            "threshold": 1,
            "window_minutes": 60,
            "channel": "email",
            "target": "ops@example.com",
            "enabled": True,
        },
    )
    evaluated = await client.post(
        f"/orgs/{organization_id}/alerts/evaluate",
        headers={"Authorization": f"Bearer {token}"},
    )
    listed = await client.get(
        f"/orgs/{organization_id}/alert-events",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert created.status_code == 201
    assert evaluated.status_code == 200
    assert evaluated.json()["data"][0]["metric"] == "budget"
    assert listed.status_code == 200
    assert listed.json()["data"][0]["value"] == "5.00000000"


async def test_org_model_alias_overrides_static_routing(client):
    signup = await _signup(client, "routing-phase@example.com", "Routing Phase Org")
    token = signup["access_token"]
    organization_id = signup["organizations"][0]["id"]
    raw_key = await _seed_key_and_request(organization_id)

    upserted = await client.put(
        f"/orgs/{organization_id}/routing/model-aliases/custom-fast",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "alias": "custom-fast",
            "routing_strategy": "weighted",
            "primary_provider": "fake_error",
            "primary_model": "fake-error-model",
            "enabled": True,
            "fallback": [{"provider": "fake", "model": "fake-chat-model", "priority": 1, "weight": 1000}],
        },
    )
    response = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {raw_key}"},
        json={"model": "custom-fast", "messages": [{"role": "user", "content": "hello"}]},
    )

    assert upserted.status_code == 200
    assert response.status_code == 200
    assert response.json()["model"] == "fake-chat-model"


async def test_fastest_routing_uses_observed_latency(client):
    signup = await _signup(client, "fastest-routing@example.com", "Fastest Routing Org")
    token = signup["access_token"]
    organization_id = signup["organizations"][0]["id"]
    raw_key = await _seed_key_and_request(organization_id)
    await _seed_latency_samples(organization_id, raw_key)

    upserted = await client.put(
        f"/orgs/{organization_id}/routing/model-aliases/fastest-custom",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "alias": "fastest-custom",
            "routing_strategy": "fastest",
            "primary_provider": "fake_error",
            "primary_model": "fake-error-model",
            "enabled": True,
            "fallback": [{"provider": "fake", "model": "fake-chat-model", "priority": 1, "weight": 100}],
        },
    )
    response = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {raw_key}"},
        json={"model": "fastest-custom", "messages": [{"role": "user", "content": "use fastest target"}]},
    )

    assert upserted.status_code == 200
    assert response.status_code == 200
    assert response.json()["model"] == "fake-chat-model"


async def test_enterprise_settings_enforce_gateway_ip_allowlist(client):
    signup = await _signup(client, "enterprise-phase@example.com", "Enterprise Phase Org")
    token = signup["access_token"]
    organization_id = signup["organizations"][0]["id"]
    raw_key = await _seed_key_and_request(organization_id)

    settings = await client.put(
        f"/orgs/{organization_id}/enterprise/settings",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "ip_allowlist": ["203.0.113.10"],
            "no_log_mode": True,
            "data_retention_days": 30,
            "sso_enabled": True,
        },
    )
    blocked = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {raw_key}", "X-Forwarded-For": "198.51.100.7"},
        json={"model": "fake-fast", "messages": [{"role": "user", "content": "blocked"}]},
    )
    allowed = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {raw_key}", "X-Forwarded-For": "203.0.113.10"},
        json={"model": "fake-fast", "messages": [{"role": "user", "content": "allowed"}]},
    )
    audit = await client.get(
        f"/orgs/{organization_id}/audit-logs",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert settings.status_code == 200
    assert settings.json()["no_log_mode"] is True
    assert blocked.status_code == 403
    assert allowed.status_code == 200
    assert audit.status_code == 200
    assert audit.json()["data"][0]["action"] == "enterprise_settings.updated"

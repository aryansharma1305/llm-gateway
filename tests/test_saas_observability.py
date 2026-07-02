from datetime import UTC, datetime
from decimal import Decimal

from app.db.models import ApiKey, LlmRequest, ProviderAttempt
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


async def _seed_request_log(organization_id: str, *, status: str = "success") -> tuple[str, str]:
    async with AsyncSessionLocal() as session:
        api_key = ApiKey(
            organization_id=organization_id,
            key_hash=hash_api_key(f"logs-key-{organization_id}-{status}"),
            name=f"{status.title()} Key",
            team="observability",
            prefix=f"gw_{status}",
        )
        session.add(api_key)
        await session.flush()
        request_log = LlmRequest(
            organization_id=organization_id,
            api_key_id=api_key.id,
            request_id=f"req_{status}_123",
            model_alias="gpt-4o",
            provider="openai",
            provider_model="gpt-4o-2024-08-06",
            input_tokens=120,
            output_tokens=80,
            estimated_cost_usd=Decimal("0.0012"),
            billable_cost_usd=Decimal("0.0015"),
            latency_ms=420,
            cache_hit=False,
            fallback_used=status == "error",
            status=status,
            error_message="Provider timeout" if status == "error" else None,
            redacted_request='{"messages":[{"role":"user","content":"[redacted]"}]}',
            redacted_response='{"choices":[{"message":{"content":"[redacted]"}}]}',
            created_at=datetime.now(UTC),
        )
        session.add(request_log)
        await session.flush()
        session.add(
            ProviderAttempt(
                organization_id=organization_id,
                request_log_id=request_log.id,
                api_key_id=api_key.id,
                model_alias=request_log.model_alias,
                provider=request_log.provider,
                provider_model=request_log.provider_model,
                status=status,
                latency_ms=410,
                error_message=request_log.error_message,
                created_at=datetime.now(UTC),
            )
        )
        await session.commit()
        return request_log.id, api_key.id


async def test_request_logs_list_and_filter(client):
    signup = await _signup(client, "logs-owner@example.com", "Logs Org")
    token = signup["access_token"]
    organization_id = signup["organizations"][0]["id"]
    await _seed_request_log(organization_id, status="success")
    error_log_id, _ = await _seed_request_log(organization_id, status="error")

    listed = await client.get(
        f"/orgs/{organization_id}/request-logs",
        headers={"Authorization": f"Bearer {token}"},
    )
    filtered = await client.get(
        f"/orgs/{organization_id}/request-logs?status=error&q=timeout",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert listed.status_code == 200
    assert len(listed.json()["data"]) == 2
    assert filtered.status_code == 200
    assert [row["id"] for row in filtered.json()["data"]] == [error_log_id]
    assert filtered.json()["data"][0]["api_key_name"] == "Error Key"


async def test_request_log_detail_includes_attempts_and_redacted_payloads(client):
    signup = await _signup(client, "logs-detail@example.com", "Logs Detail Org")
    token = signup["access_token"]
    organization_id = signup["organizations"][0]["id"]
    log_id, _ = await _seed_request_log(organization_id, status="error")

    response = await client.get(
        f"/orgs/{organization_id}/request-logs/{log_id}",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["log"]["id"] == log_id
    assert body["attempts"][0]["provider"] == "openai"
    assert body["redacted_request"] is not None
    assert body["redacted_response"] is not None


async def test_request_logs_are_org_scoped(client):
    first = await _signup(client, "logs-first@example.com", "Logs First Org")
    second = await _signup(client, "logs-second@example.com", "Logs Second Org")
    second_org_id = second["organizations"][0]["id"]
    log_id, _ = await _seed_request_log(second_org_id, status="success")

    response = await client.get(
        f"/orgs/{second_org_id}/request-logs/{log_id}",
        headers={"Authorization": f"Bearer {first['access_token']}"},
    )

    assert response.status_code == 404

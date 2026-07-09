from datetime import UTC, datetime
from decimal import Decimal

from app.db.models import ApiKey, LlmRequest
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


async def _seed_metered_request(
    organization_id: str,
    *,
    suffix: str,
    provider_cost: str,
    billable_cost: str,
) -> None:
    async with AsyncSessionLocal() as session:
        api_key = ApiKey(
            organization_id=organization_id,
            key_hash=hash_api_key(f"metering-key-{organization_id}-{suffix}"),
            name=f"Metering Key {suffix}",
            team="finance",
            prefix=f"gw_meter_{suffix}",
        )
        session.add(api_key)
        await session.flush()
        session.add(
            LlmRequest(
                organization_id=organization_id,
                api_key_id=api_key.id,
                request_id=f"req_meter_{suffix}",
                model_alias="gpt-4o",
                provider="openai",
                provider_model="gpt-4o-2024-08-06",
                input_tokens=100,
                output_tokens=50,
                estimated_cost_usd=Decimal(provider_cost),
                billable_cost_usd=Decimal(billable_cost),
                latency_ms=250,
                cache_hit=suffix == "cache",
                fallback_used=False,
                status="success",
                created_at=datetime.now(UTC),
            )
        )
        await session.commit()


async def test_usage_summary_exposes_provider_billable_and_margin(client):
    signup = await _signup(client, "metering-summary@example.com", "Metering Summary Org")
    token = signup["access_token"]
    organization_id = signup["organizations"][0]["id"]
    await _seed_metered_request(organization_id, suffix="a", provider_cost="1.00", billable_cost="1.50")
    await _seed_metered_request(organization_id, suffix="b", provider_cost="2.00", billable_cost="3.00")

    response = await client.get(
        f"/orgs/{organization_id}/usage",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    totals = response.json()["totals"]
    assert totals["requests"] == 2
    assert totals["provider_cost_usd"] == "3.00000000"
    assert totals["billable_cost_usd"] == "4.50000000"
    assert totals["gross_margin_usd"] == "1.50000000"
    assert totals["gross_margin_rate"] == 0.3333


async def test_usage_rollups_can_be_recomputed_and_listed(client):
    signup = await _signup(client, "metering-rollups@example.com", "Metering Rollups Org")
    token = signup["access_token"]
    organization_id = signup["organizations"][0]["id"]
    await _seed_metered_request(organization_id, suffix="a", provider_cost="1.00", billable_cost="2.00")
    await _seed_metered_request(organization_id, suffix="cache", provider_cost="0.00", billable_cost="0.00")

    recomputed = await client.post(
        f"/orgs/{organization_id}/usage/rollups/recompute?period=daily&lookback=1",
        headers={"Authorization": f"Bearer {token}"},
    )
    listed = await client.get(
        f"/orgs/{organization_id}/usage/rollups?period=daily&limit=5",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert recomputed.status_code == 200
    rollup = recomputed.json()["data"][0]
    assert rollup["requests"] == 2
    assert rollup["provider_cost_usd"] == "1.00000000"
    assert rollup["billable_cost_usd"] == "2.00000000"
    assert rollup["gross_margin_usd"] == "1.00000000"
    assert rollup["cache_hits"] == 1
    assert listed.status_code == 200
    assert listed.json()["data"][0]["id"] == rollup["id"]


async def test_usage_export_returns_csv(client):
    signup = await _signup(client, "metering-export@example.com", "Metering Export Org")
    token = signup["access_token"]
    organization_id = signup["organizations"][0]["id"]
    await _seed_metered_request(organization_id, suffix="a", provider_cost="1.20", billable_cost="1.80")

    response = await client.get(
        f"/orgs/{organization_id}/usage/export?days=30",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "provider_cost_usd,billable_cost_usd,gross_margin_usd" in response.text
    assert "req_meter_a" in response.text
    assert "1.20000000,1.80000000,0.60000000" in response.text


async def test_admin_margin_report_lists_organization_margin(client):
    signup = await _signup(client, "metering-admin@example.com", "Metering Admin Org")
    organization_id = signup["organizations"][0]["id"]
    await _seed_metered_request(organization_id, suffix="a", provider_cost="2.00", billable_cost="5.00")

    response = await client.get(
        "/admin/margins",
        headers={"Authorization": "Bearer test-admin-key"},
    )

    assert response.status_code == 200
    org_rows = [row for row in response.json()["data"] if row["organization_id"] == organization_id]
    assert org_rows
    assert org_rows[0]["provider_cost_usd"] == "2.00000000"
    assert org_rows[0]["billable_cost_usd"] == "5.00000000"
    assert org_rows[0]["gross_margin_usd"] == "3.00000000"

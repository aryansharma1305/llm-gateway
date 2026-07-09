from sqlalchemy import select

from app.db.models import Organization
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


async def test_billing_summary_returns_plan_usage_and_limits(client):
    signup = await _signup(client, "billing-summary@example.com", "Billing Summary Org")
    token = signup["access_token"]
    organization_id = signup["organizations"][0]["id"]

    response = await client.get(
        f"/orgs/{organization_id}/billing/summary",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["organization"]["plan"] == "free"
    assert body["organization"]["billing_status"] == "trialing"
    assert body["current_plan"]["id"] == "free"
    assert body["limits"]["monthly_requests"] == 10_000
    assert body["usage"]["requests"] == 0


async def test_owner_can_start_checkout_and_open_portal(client):
    signup = await _signup(client, "billing-owner@example.com", "Billing Owner Org")
    token = signup["access_token"]
    organization_id = signup["organizations"][0]["id"]

    checkout = await client.post(
        f"/orgs/{organization_id}/billing/checkout",
        headers={"Authorization": f"Bearer {token}"},
        json={"plan": "pro"},
    )
    portal = await client.post(
        f"/orgs/{organization_id}/billing/portal",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert checkout.status_code == 200
    assert checkout.json()["provider"] == "development"
    assert checkout.json()["session_id"].startswith("dev_checkout_")
    assert portal.status_code == 200
    assert portal.json()["provider"] == "development"


async def test_non_owner_cannot_start_checkout(client):
    owner_signup = await _signup(client, "billing-role-owner@example.com", "Billing Role Org")
    owner_token = owner_signup["access_token"]
    organization_id = owner_signup["organizations"][0]["id"]
    invite = await client.post(
        f"/orgs/{organization_id}/invites",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"email": "billing-admin@example.com", "role": "admin"},
    )
    admin = await client.post(
        "/auth/accept-invite",
        json={
            "invite_token": invite.json()["invite_token"],
            "name": "Admin",
            "password": "admin-password",
        },
    )

    response = await client.post(
        f"/orgs/{organization_id}/billing/checkout",
        headers={"Authorization": f"Bearer {admin.json()['access_token']}"},
        json={"plan": "pro"},
    )

    assert response.status_code == 403


async def test_billing_webhook_updates_plan_and_status(client):
    signup = await _signup(client, "billing-webhook@example.com", "Billing Webhook Org")
    organization_id = signup["organizations"][0]["id"]

    response = await client.post(
        "/billing/webhook",
        json={
            "type": "checkout.session.completed",
            "data": {
                "object": {
                    "customer": "cus_test_123",
                    "subscription": "sub_test_123",
                    "metadata": {"organization_id": organization_id, "plan": "team"},
                }
            },
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "processed"
    async with AsyncSessionLocal() as session:
        organization = await session.scalar(select(Organization).where(Organization.id == organization_id))
    assert organization.plan == "team"
    assert organization.billing_status == "active"
    assert organization.stripe_customer_id == "cus_test_123"
    assert organization.stripe_subscription_id == "sub_test_123"


async def test_free_plan_blocks_api_keys_over_limit(client):
    signup = await _signup(client, "billing-limit@example.com", "Billing Limit Org")
    token = signup["access_token"]
    organization_id = signup["organizations"][0]["id"]

    for index in range(3):
        response = await client.post(
            f"/orgs/{organization_id}/api-keys",
            headers={"Authorization": f"Bearer {token}"},
            json={"name": f"Key {index}", "team": "platform"},
        )
        assert response.status_code == 201

    blocked = await client.post(
        f"/orgs/{organization_id}/api-keys",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "Too many", "team": "platform"},
    )

    assert blocked.status_code == 402
    assert "allows 3 active API keys" in blocked.json()["detail"]


async def test_inactive_billing_blocks_gateway_traffic(client):
    signup = await _signup(client, "billing-gateway@example.com", "Billing Gateway Org")
    token = signup["access_token"]
    organization_id = signup["organizations"][0]["id"]
    created = await client.post(
        f"/orgs/{organization_id}/api-keys",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "Gateway Key", "team": "platform"},
    )
    secret_key = created.json()["secret_key"]
    async with AsyncSessionLocal() as session:
        organization = await session.scalar(select(Organization).where(Organization.id == organization_id))
        organization.billing_status = "canceled"
        await session.commit()

    response = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {secret_key}"},
        json={"model": "fake-fast", "messages": [{"role": "user", "content": "hello"}]},
    )

    assert response.status_code == 402
    assert "billing is inactive" in response.json()["detail"]

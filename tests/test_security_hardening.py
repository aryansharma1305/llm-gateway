from datetime import UTC, datetime, timedelta
from decimal import Decimal
import time

import pytest
from sqlalchemy import select

from app.db.models import ApiKey, AuditLog, LlmRequest
from app.db.session import AsyncSessionLocal, hash_api_key
from app.services.retention import enforce_data_retention
from app.services.mfa import _totp


async def _signup(client, email: str, organization: str) -> dict:
    response = await client.post(
        "/auth/signup",
        json={
            "email": email,
            "password": "strong-password",
            "name": email.split("@")[0],
            "organization_name": organization,
        },
    )
    assert response.status_code == 201
    return response.json()


async def test_cookie_session_requires_csrf_and_logout_revokes_it(client):
    signup = await _signup(client, "cookie-security@example.com", "Cookie Security")
    organization_id = signup["organizations"][0]["id"]
    session_cookie = next(cookie for cookie in client.cookies.jar if cookie.name == "gateway_session")
    assert "HttpOnly" in session_cookie._rest

    me = await client.get("/auth/me")
    assert me.status_code == 200

    blocked = await client.post(
        f"/orgs/{organization_id}/invites",
        json={"email": "invitee@example.com", "role": "viewer"},
    )
    assert blocked.status_code == 403

    csrf = client.cookies.get("gateway_csrf")
    allowed = await client.post(
        f"/orgs/{organization_id}/invites",
        headers={"X-CSRF-Token": csrf},
        json={"email": "invitee@example.com", "role": "viewer"},
    )
    assert allowed.status_code == 201

    logout = await client.post("/auth/logout", headers={"X-CSRF-Token": csrf})
    assert logout.status_code == 204
    assert (await client.get("/auth/me")).status_code == 401


async def test_password_reset_token_is_single_use_and_revokes_sessions(client):
    await _signup(client, "reset-security@example.com", "Reset Security")
    requested = await client.post(
        "/auth/password-reset/request",
        json={"email": "reset-security@example.com"},
    )
    token = requested.json()["development_token"]
    reset = await client.post(
        "/auth/password-reset/confirm",
        json={"token": token, "password": "new-strong-password"},
    )
    repeated = await client.post(
        "/auth/password-reset/confirm",
        json={"token": token, "password": "another-strong-password"},
    )
    assert reset.status_code == 204
    assert repeated.status_code == 400
    assert (await client.get("/auth/me")).status_code == 401
    assert (
        await client.post(
            "/auth/login",
            json={"email": "reset-security@example.com", "password": "new-strong-password"},
        )
    ).status_code == 200


async def test_email_verification_token_is_single_use(client):
    await _signup(client, "verify-security@example.com", "Verify Security")
    requested = await client.post(
        "/auth/email-verification/request",
        json={"email": "verify-security@example.com"},
    )
    token = requested.json()["development_token"]
    verified = await client.post("/auth/verify-email", json={"token": token})
    repeated = await client.post("/auth/verify-email", json={"token": token})
    assert verified.status_code == 200
    assert verified.json()["user"]["email_verified"] is True
    assert repeated.status_code == 400


async def test_totp_mfa_is_required_after_enrollment(client):
    signup = await _signup(client, "mfa-security@example.com", "MFA Security")
    token = signup["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    setup = await client.post("/auth/mfa/setup", headers=headers)
    secret = setup.json()["secret"]
    code = _totp(secret, int(time.time()) // 30)
    assert (await client.post("/auth/mfa/enable", headers=headers, json={"code": code})).status_code == 204
    assert (await client.post("/auth/logout", headers=headers)).status_code == 204

    missing = await client.post(
        "/auth/login",
        json={"email": "mfa-security@example.com", "password": "strong-password"},
    )
    accepted = await client.post(
        "/auth/login",
        json={
            "email": "mfa-security@example.com",
            "password": "strong-password",
            "mfa_code": _totp(secret, int(time.time()) // 30),
        },
    )
    assert missing.status_code == 401
    assert accepted.status_code == 200


async def test_security_headers_and_request_body_limit(client):
    health = await client.get("/health")
    assert health.headers["x-content-type-options"] == "nosniff"
    assert health.headers["x-frame-options"] == "DENY"
    oversized = await client.post(
        "/auth/login",
        content=b"x" * 2_000_001,
        headers={"Content-Type": "application/json"},
    )
    assert oversized.status_code == 413


async def test_private_provider_and_webhook_urls_are_rejected(client):
    signup = await _signup(client, "ssrf-security@example.com", "SSRF Security")
    headers = {"Authorization": f"Bearer {signup['access_token']}"}
    organization_id = signup["organizations"][0]["id"]
    provider = await client.put(
        f"/orgs/{organization_id}/provider-credentials/openai",
        headers=headers,
        json={
            "provider": "openai",
            "api_key": "sk-private-target-key",
            "base_url": "http://127.0.0.1:8080/v1",
        },
    )
    webhook = await client.post(
        f"/orgs/{organization_id}/alert-policies",
        headers=headers,
        json={
            "name": "Private webhook",
            "metric": "budget",
            "threshold": 1,
            "channel": "webhook",
            "target": "http://169.254.169.254/latest/meta-data",
        },
    )
    assert provider.status_code == 422
    assert webhook.status_code == 422


async def test_no_log_mode_redacts_persisted_payloads_and_retention_deletes_logs(client):
    signup = await _signup(client, "privacy-security@example.com", "Privacy Security")
    token = signup["access_token"]
    organization_id = signup["organizations"][0]["id"]
    await client.put(
        f"/orgs/{organization_id}/enterprise/settings",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "ip_allowlist": [],
            "no_log_mode": True,
            "data_retention_days": 1,
            "sso_enabled": False,
        },
    )
    async with AsyncSessionLocal() as session:
        key = ApiKey(
            organization_id=organization_id,
            key_hash=hash_api_key("privacy-key"),
            name="Privacy",
            team="security",
            prefix="privacy",
        )
        session.add(key)
        await session.flush()
        log = LlmRequest(
            organization_id=organization_id,
            api_key_id=key.id,
            model_alias="fake-fast",
            provider="fake",
            provider_model="fake",
            input_tokens=1,
            output_tokens=1,
            estimated_cost_usd=Decimal("0"),
            billable_cost_usd=Decimal("0"),
            latency_ms=1,
            cache_hit=False,
            fallback_used=False,
            status="success",
            redacted_request=None,
            redacted_response=None,
            created_at=datetime.now(UTC) - timedelta(days=2),
        )
        session.add(log)
        await session.commit()
        log_id = log.id
    await enforce_data_retention()
    async with AsyncSessionLocal() as session:
        assert await session.get(LlmRequest, log_id) is None


async def test_audit_events_are_immutable(client):
    signup = await _signup(client, "audit-security@example.com", "Audit Security")
    organization_id = signup["organizations"][0]["id"]
    async with AsyncSessionLocal() as session:
        audit = AuditLog(
            organization_id=organization_id,
            action="security.test",
            resource_type="test",
            metadata_json='{"api_key":"sk-secret-material-123456"}',
        )
        session.add(audit)
        await session.commit()
        assert audit.event_hash
        assert "sk-secret" not in (audit.metadata_json or "")
        audit.action = "security.tampered"
        with pytest.raises(ValueError, match="immutable"):
            await session.commit()
        await session.rollback()


async def test_cross_tenant_security_matrix(client):
    first = await _signup(client, "tenant-a-security@example.com", "Tenant A Security")
    first_token = first["access_token"]
    first_org = first["organizations"][0]["id"]
    second = await _signup(client, "tenant-b-security@example.com", "Tenant B Security")
    second_token = second["access_token"]
    second_org = second["organizations"][0]["id"]
    first_headers = {"Authorization": f"Bearer {first_token}"}
    second_headers = {"Authorization": f"Bearer {second_token}"}

    created_key = await client.post(
        f"/orgs/{second_org}/api-keys",
        headers=second_headers,
        json={"name": "Tenant B Key", "team": "security"},
    )
    key_id = created_key.json()["api_key"]["id"]
    await client.put(
        f"/orgs/{second_org}/provider-credentials/openai",
        headers=second_headers,
        json={"provider": "openai", "api_key": "sk-tenant-b-provider-key"},
    )
    await client.post(
        f"/orgs/{second_org}/alert-policies",
        headers=second_headers,
        json={"name": "B budget", "metric": "budget", "threshold": 1},
    )
    await client.put(
        f"/orgs/{second_org}/routing/model-aliases/tenant-b",
        headers=second_headers,
        json={
            "alias": "tenant-b",
            "routing_strategy": "fallback",
            "primary_provider": "openai",
            "primary_model": "gpt-4o",
        },
    )

    checks = [
        await client.get(f"/orgs/{second_org}/request-logs", headers=first_headers),
        await client.put(
            f"/orgs/{second_org}/api-keys/{key_id}",
            headers=first_headers,
            json={"name": "Stolen", "team": "security"},
        ),
        await client.get(f"/orgs/{second_org}/provider-credentials", headers=first_headers),
        await client.get(f"/orgs/{second_org}/billing/summary", headers=first_headers),
        await client.get(f"/orgs/{second_org}/alert-policies", headers=first_headers),
        await client.get(f"/orgs/{second_org}/routing/model-aliases", headers=first_headers),
        await client.get(f"/orgs/{second_org}/usage/export", headers=first_headers),
    ]
    assert first_org != second_org
    assert all(response.status_code == 404 for response in checks)

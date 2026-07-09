from sqlalchemy import select

from app.db.models import ProviderCredential
from app.db.session import AsyncSessionLocal
from app.services.credential_vault import decrypt_provider_secret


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


async def test_provider_credentials_are_encrypted_and_masked(client):
    signup = await _signup(client, "vault-owner@example.com", "Vault Org")
    token = signup["access_token"]
    organization_id = signup["organizations"][0]["id"]

    response = await client.put(
        f"/orgs/{organization_id}/provider-credentials/openai",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "provider": "openai",
            "api_key": "sk-test-encrypted-provider-key",
            "base_url": "https://api.openai.com/v1",
            "enabled": True,
        },
    )

    assert response.status_code == 200
    assert response.json()["data"]["key_hint"] == "sk-...-key"
    async with AsyncSessionLocal() as session:
        credential = await session.scalar(
            select(ProviderCredential).where(
                ProviderCredential.organization_id == organization_id,
                ProviderCredential.provider == "openai",
            )
        )

    assert credential is not None
    assert credential.encrypted_api_key.startswith("fernet:")
    assert "sk-test-encrypted-provider-key" not in credential.encrypted_api_key
    assert decrypt_provider_secret(credential.encrypted_api_key) == "sk-test-encrypted-provider-key"


async def test_provider_credentials_can_be_rotated_and_tested(client):
    signup = await _signup(client, "vault-rotate@example.com", "Vault Rotate Org")
    token = signup["access_token"]
    organization_id = signup["organizations"][0]["id"]
    await client.put(
        f"/orgs/{organization_id}/provider-credentials/openai",
        headers={"Authorization": f"Bearer {token}"},
        json={"provider": "openai", "api_key": "sk-original-provider-key", "enabled": True},
    )

    rotated = await client.post(
        f"/orgs/{organization_id}/provider-credentials/openai/rotate",
        headers={"Authorization": f"Bearer {token}"},
        json={"provider": "openai", "api_key": "sk-rotated-provider-key", "enabled": True},
    )
    tested = await client.post(
        f"/orgs/{organization_id}/provider-credentials/openai/test",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert rotated.status_code == 200
    assert rotated.json()["data"]["key_hint"] == "sk-...-key"
    assert tested.status_code == 200
    assert tested.json()["status"] == "ok"
    async with AsyncSessionLocal() as session:
        credential = await session.scalar(
            select(ProviderCredential).where(
                ProviderCredential.organization_id == organization_id,
                ProviderCredential.provider == "openai",
            )
        )
    assert decrypt_provider_secret(credential.encrypted_api_key) == "sk-rotated-provider-key"

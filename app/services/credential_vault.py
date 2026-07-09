import base64
from dataclasses import dataclass
from hashlib import sha256

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.models import ProviderCredential
from app.providers.base import ProviderError


@dataclass(frozen=True)
class RuntimeProviderCredential:
    provider: str
    api_key: str
    base_url: str | None


def encrypt_provider_secret(secret: str) -> str:
    return f"fernet:{_fernet().encrypt(secret.encode('utf-8')).decode('ascii')}"


def decrypt_provider_secret(encrypted_secret: str) -> str:
    if encrypted_secret.startswith("dev-plaintext:"):
        return encrypted_secret.removeprefix("dev-plaintext:")
    if not encrypted_secret.startswith("fernet:"):
        raise ProviderError("Provider credential uses an unsupported encryption format")
    token = encrypted_secret.removeprefix("fernet:")
    try:
        return _fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise ProviderError("Provider credential cannot be decrypted") from exc


async def load_runtime_provider_credentials(
    session: AsyncSession,
    *,
    organization_id: str,
) -> dict[str, RuntimeProviderCredential]:
    credentials = (
        await session.scalars(
            select(ProviderCredential).where(
                ProviderCredential.organization_id == organization_id,
                ProviderCredential.enabled.is_(True),
            )
        )
    ).all()
    runtime: dict[str, RuntimeProviderCredential] = {}
    for credential in credentials:
        runtime[credential.provider] = RuntimeProviderCredential(
            provider=credential.provider,
            api_key=decrypt_provider_secret(credential.encrypted_api_key),
            base_url=credential.base_url,
        )
    return runtime


async def test_provider_credential(
    *,
    provider: str,
    encrypted_api_key: str,
    base_url: str | None,
) -> dict[str, str]:
    api_key = decrypt_provider_secret(encrypted_api_key)
    if len(api_key.strip()) < 3:
        raise ProviderError("Provider API key is too short")
    if provider not in {"openai", "anthropic", "gemini", "groq", "fake"}:
        raise ProviderError("Unsupported provider")
    return {
        "status": "ok",
        "provider": provider,
        "mode": "format-check",
        "base_url": base_url or "default",
    }


def key_hint(encrypted_secret: str) -> str:
    raw = decrypt_provider_secret(encrypted_secret)
    if len(raw) <= 8:
        return "configured"
    return f"{raw[:3]}...{raw[-4:]}"


def _fernet() -> Fernet:
    settings = get_settings()
    raw_key = settings.provider_encryption_key or settings.auth_token_secret
    if raw_key.startswith("fernet:"):
        key = raw_key.removeprefix("fernet:").encode("ascii")
    else:
        key = base64.urlsafe_b64encode(sha256(raw_key.encode("utf-8")).digest())
    return Fernet(key)

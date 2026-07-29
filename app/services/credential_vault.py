import base64
from dataclasses import dataclass
from hashlib import sha256

from cryptography.fernet import Fernet, InvalidToken
import httpx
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
        if get_settings().is_production:
            raise ProviderError("Plaintext provider credentials are disabled in production")
        return encrypted_secret.removeprefix("dev-plaintext:")
    if not encrypted_secret.startswith("fernet:"):
        raise ProviderError("Provider credential uses an unsupported encryption format")
    token = encrypted_secret.removeprefix("fernet:")
    try:
        for fernet in _fernets():
            try:
                return fernet.decrypt(token.encode("ascii")).decode("utf-8")
            except InvalidToken:
                continue
        raise ProviderError("Provider credential cannot be decrypted")
    except (UnicodeDecodeError, ValueError) as exc:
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
    if get_settings().provider_live_test:
        await _perform_live_test(provider, api_key, base_url)
    return {
        "status": "ok",
        "provider": provider,
        "mode": "live" if get_settings().provider_live_test else "format-check",
        "base_url": base_url or "default",
    }


def key_hint(encrypted_secret: str) -> str:
    raw = decrypt_provider_secret(encrypted_secret)
    if len(raw) <= 8:
        return "configured"
    return f"{raw[:3]}...{raw[-4:]}"


async def rotate_provider_encryption(
    session: AsyncSession,
    *,
    organization_id: str,
) -> int:
    credentials = (
        await session.scalars(
            select(ProviderCredential).where(ProviderCredential.organization_id == organization_id)
        )
    ).all()
    for credential in credentials:
        credential.encrypted_api_key = encrypt_provider_secret(
            decrypt_provider_secret(credential.encrypted_api_key)
        )
    await session.commit()
    return len(credentials)


async def _perform_live_test(provider: str, api_key: str, base_url: str | None) -> None:
    defaults = {
        "openai": "https://api.openai.com/v1",
        "anthropic": "https://api.anthropic.com/v1",
        "gemini": "https://generativelanguage.googleapis.com/v1beta",
        "groq": "https://api.groq.com/openai/v1",
    }
    root = (base_url or defaults[provider]).rstrip("/")
    headers: dict[str, str] = {}
    if provider in {"openai", "groq"}:
        url = f"{root}/models"
        headers["Authorization"] = f"Bearer {api_key}"
    elif provider == "anthropic":
        url = f"{root}/models"
        headers.update({"x-api-key": api_key, "anthropic-version": "2023-06-01"})
    else:
        url = f"{root}/models?key={api_key}"
    try:
        async with httpx.AsyncClient(timeout=get_settings().provider_timeout_seconds) as client:
            response = await client.get(url, headers=headers)
        if response.status_code >= 400:
            raise ProviderError(f"Provider rejected the credential (HTTP {response.status_code})")
    except httpx.HTTPError as exc:
        raise ProviderError("Provider connection test failed") from exc


def _fernet() -> Fernet:
    return _fernets()[0]


def _fernets() -> list[Fernet]:
    settings = get_settings()
    raw_key = settings.provider_encryption_key
    if not raw_key:
        if settings.is_production:
            raise ProviderError("PROVIDER_ENCRYPTION_KEY is required")
        raw_key = settings.auth_token_secret
    return [_build_fernet(key) for key in [raw_key, *settings.previous_provider_encryption_keys]]


def _build_fernet(raw_key: str) -> Fernet:
    if raw_key.startswith("fernet:"):
        key = raw_key.removeprefix("fernet:").encode("ascii")
    else:
        key = base64.urlsafe_b64encode(sha256(raw_key.encode("utf-8")).digest())
    return Fernet(key)

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "LLM Gateway"
    environment: str = "development"
    database_url: str = "sqlite+aiosqlite:///./gateway.db"
    redis_url: str = "redis://localhost:6379/0"
    model_config_path: str = "config/models.yaml"
    bootstrap_api_keys: str = "dev-key"
    bootstrap_organization_name: str = "Development Org"
    bootstrap_organization_slug: str = "development"
    bootstrap_user_email: str = "owner@example.com"
    bootstrap_user_name: str = "Development Owner"
    admin_api_key: str = "admin-dev-key"
    auth_token_secret: str = "dev-auth-token-secret-change-me"
    auth_token_ttl_seconds: int = Field(default=86_400, ge=300)
    openai_api_key: str | None = None
    anthropic_api_key: str | None = None
    gemini_api_key: str | None = None
    groq_api_key: str | None = None
    provider_encryption_key: str | None = None
    anthropic_base_url: str = "https://api.anthropic.com"
    gemini_base_url: str = "https://generativelanguage.googleapis.com"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    provider_timeout_seconds: int = Field(default=30, ge=1)
    redis_health_required: bool = True
    cache_ttl_seconds: int = Field(default=3600, ge=1)
    stripe_secret_key: str | None = None
    stripe_webhook_secret: str | None = None
    stripe_success_url: str = "http://127.0.0.1:3000/?billing=success"
    stripe_cancel_url: str = "http://127.0.0.1:3000/?billing=cancelled"
    stripe_portal_return_url: str = "http://127.0.0.1:3000/?billing=portal"
    stripe_price_pro: str | None = None
    stripe_price_team: str | None = None
    stripe_price_enterprise: str | None = None

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def bootstrap_key_values(self) -> list[str]:
        return [key.strip() for key in self.bootstrap_api_keys.split(",") if key.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


def load_model_config(path: str | Path | None = None) -> dict[str, Any]:
    settings = get_settings()
    config_path = Path(path or settings.model_config_path)
    if not config_path.exists():
        raise FileNotFoundError(f"Model config not found: {config_path}")

    with config_path.open("r", encoding="utf-8") as file:
        data = yaml.safe_load(file) or {}

    models = data.get("models")
    if not isinstance(models, dict):
        raise ValueError("Model config must contain a 'models' mapping")

    return data

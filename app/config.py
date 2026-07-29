from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import Field, model_validator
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
    auth_token_ttl_seconds: int = Field(default=900, ge=300, le=86_400)
    auth_cookie_name: str = "gateway_session"
    csrf_cookie_name: str = "gateway_csrf"
    require_email_verification: bool = False
    email_token_ttl_seconds: int = Field(default=3600, ge=300, le=86_400)
    password_reset_ttl_seconds: int = Field(default=900, ge=300, le=3600)
    dashboard_public_url: str = "http://127.0.0.1:3000"
    smtp_host: str | None = None
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from_email: str = "no-reply@example.com"
    smtp_starttls: bool = True
    mfa_encryption_key: str | None = None
    openai_api_key: str | None = None
    anthropic_api_key: str | None = None
    gemini_api_key: str | None = None
    groq_api_key: str | None = None
    provider_encryption_key: str | None = None
    provider_encryption_key_previous: str = ""
    anthropic_base_url: str = "https://api.anthropic.com"
    gemini_base_url: str = "https://generativelanguage.googleapis.com"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    provider_timeout_seconds: int = Field(default=30, ge=1)
    provider_live_test: bool = False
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
    cors_allowed_origins: str = "http://127.0.0.1:3000,http://localhost:3000"
    trusted_proxy_cidrs: str = "127.0.0.1/32,::1/128"
    force_https: bool = False
    max_request_body_bytes: int = Field(default=2_000_000, ge=1024, le=50_000_000)
    retention_cleanup_interval_seconds: int = Field(default=3600, ge=60)

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def bootstrap_key_values(self) -> list[str]:
        return [key.strip() for key in self.bootstrap_api_keys.split(",") if key.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_allowed_origins.split(",") if origin.strip()]

    @property
    def trusted_proxy_networks(self) -> list[str]:
        return [network.strip() for network in self.trusted_proxy_cidrs.split(",") if network.strip()]

    @property
    def previous_provider_encryption_keys(self) -> list[str]:
        return [key.strip() for key in self.provider_encryption_key_previous.split(",") if key.strip()]

    @model_validator(mode="after")
    def validate_production_security(self) -> "Settings":
        if not self.is_production:
            return self
        errors: list[str] = []
        if self.database_url.startswith("sqlite"):
            errors.append("DATABASE_URL must use production Postgres")
        if not self.provider_encryption_key:
            errors.append("PROVIDER_ENCRYPTION_KEY is required")
        if not self.provider_live_test:
            errors.append("PROVIDER_LIVE_TEST must be enabled")
        if self.auth_token_secret == "dev-auth-token-secret-change-me" or len(self.auth_token_secret) < 32:
            errors.append("AUTH_TOKEN_SECRET must be a dedicated value of at least 32 characters")
        if self.bootstrap_key_values:
            errors.append("BOOTSTRAP_API_KEYS must be empty")
        if self.admin_api_key in {"", "admin-dev-key"}:
            errors.append("ADMIN_API_KEY must be a non-default value")
        if not self.force_https:
            errors.append("FORCE_HTTPS must be enabled")
        if not self.cors_origins or any(origin == "*" or not origin.startswith("https://") for origin in self.cors_origins):
            errors.append("CORS_ALLOWED_ORIGINS must contain only explicit HTTPS origins")
        if not self.dashboard_public_url.startswith("https://"):
            errors.append("DASHBOARD_PUBLIC_URL must use HTTPS")
        if not self.require_email_verification:
            errors.append("REQUIRE_EMAIL_VERIFICATION must be enabled")
        if not self.smtp_host or self.smtp_from_email == "no-reply@example.com":
            errors.append("SMTP_HOST and a production SMTP_FROM_EMAIL are required")
        if self.stripe_secret_key and not self.stripe_webhook_secret:
            errors.append("STRIPE_WEBHOOK_SECRET is required when Stripe is enabled")
        if errors:
            raise ValueError("Invalid production security configuration: " + "; ".join(errors))
        return self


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

from collections.abc import AsyncIterator
from hashlib import sha256

from decimal import Decimal

from sqlalchemy import inspect, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import get_settings, load_model_config
from app.db.models import (
    ApiKey,
    Base,
    ModelAlias,
    ModelFallback,
    Organization,
    OrganizationMember,
    ProviderCredential,
    ProviderRate,
    User,
)
from app.services.credential_vault import encrypt_provider_secret

settings = get_settings()
engine = create_async_engine(settings.database_url, future=True)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_db_session() -> AsyncIterator[AsyncSession]:
    async with AsyncSessionLocal() as session:
        yield session


def hash_api_key(raw_key: str) -> str:
    return sha256(raw_key.encode("utf-8")).hexdigest()


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await _ensure_sqlite_saas_columns(conn)


async def seed_bootstrap_api_keys() -> None:
    settings = get_settings()
    if settings.is_production:
        return
    if not settings.bootstrap_key_values:
        return

    async with AsyncSessionLocal() as session:
        organization = await ensure_bootstrap_organization(session)
        user = await ensure_bootstrap_user(session, organization_id=organization.id)

        for raw_key in settings.bootstrap_key_values:
            key_hash = hash_api_key(raw_key)
            existing = await session.scalar(select(ApiKey).where(ApiKey.key_hash == key_hash))
            if existing:
                if not existing.organization_id:
                    existing.organization_id = organization.id
                if not existing.created_by_user_id:
                    existing.created_by_user_id = user.id
                if not existing.prefix:
                    existing.prefix = raw_key[:8]
                continue

            session.add(
                ApiKey(
                    organization_id=organization.id,
                    key_hash=key_hash,
                    name=f"bootstrap-{raw_key[:8]}",
                    team="development",
                    prefix=raw_key[:8],
                    created_by_user_id=user.id,
                )
            )
        await session.commit()


async def ensure_bootstrap_organization(session: AsyncSession) -> Organization:
    settings = get_settings()
    organization = await session.scalar(
        select(Organization).where(Organization.slug == settings.bootstrap_organization_slug)
    )
    if organization:
        return organization

    organization = Organization(
        name=settings.bootstrap_organization_name,
        slug=settings.bootstrap_organization_slug,
    )
    session.add(organization)
    await session.flush()
    return organization


async def ensure_bootstrap_user(session: AsyncSession, *, organization_id: str) -> User:
    settings = get_settings()
    user = await session.scalar(select(User).where(User.email == settings.bootstrap_user_email))
    if not user:
        user = User(
            email=settings.bootstrap_user_email,
            password_hash="bootstrap-disabled",
            name=settings.bootstrap_user_name,
            email_verified=True,
        )
        session.add(user)
        await session.flush()

    membership = await session.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == organization_id,
            OrganizationMember.user_id == user.id,
        )
    )
    if not membership:
        session.add(
            OrganizationMember(
                organization_id=organization_id,
                user_id=user.id,
                role="owner",
            )
        )
    return user


async def seed_provider_rates() -> None:
    config = load_model_config()

    async with AsyncSessionLocal() as session:
        organization = None if settings.is_production else await ensure_bootstrap_organization(session)
        model_configs = []
        for alias, model_config in config["models"].items():
            model_configs.append(model_config)
            model_configs.extend(model_config.get("fallback", []))
            if organization:
                await _seed_model_alias(session, organization_id=organization.id, alias=alias, model_config=model_config)

        for model_config in model_configs:
            provider = model_config["provider"]
            model = model_config["model"]
            existing = await session.scalar(
                select(ProviderRate).where(
                    ProviderRate.provider == provider,
                    ProviderRate.model == model,
                )
            )
            input_rate = Decimal(str(model_config.get("input_rate_per_1m", "0")))
            output_rate = Decimal(str(model_config.get("output_rate_per_1m", "0")))

            if existing:
                existing.input_rate_per_1m = input_rate
                existing.output_rate_per_1m = output_rate
                continue

            session.add(
                ProviderRate(
                    provider=provider,
                    model=model,
                    input_rate_per_1m=input_rate,
                    output_rate_per_1m=output_rate,
                )
            )
        await session.commit()


async def _seed_model_alias(
    session: AsyncSession,
    *,
    organization_id: str,
    alias: str,
    model_config: dict,
) -> None:
    existing = await session.scalar(
        select(ModelAlias).where(
            ModelAlias.organization_id == organization_id,
            ModelAlias.alias == alias,
        )
    )
    if not existing:
        existing = ModelAlias(
            organization_id=organization_id,
            alias=alias,
            primary_provider=model_config["provider"],
            primary_model=model_config["model"],
        )
        session.add(existing)
        await session.flush()
    else:
        existing.primary_provider = model_config["provider"]
        existing.primary_model = model_config["model"]
        existing.enabled = True

    for priority, fallback_config in enumerate(model_config.get("fallback", []), start=1):
        fallback = await session.scalar(
            select(ModelFallback).where(
                ModelFallback.model_alias_id == existing.id,
                ModelFallback.priority == priority,
            )
        )
        if fallback:
            fallback.provider = fallback_config["provider"]
            fallback.model = fallback_config["model"]
            continue
        session.add(
            ModelFallback(
                model_alias_id=existing.id,
                provider=fallback_config["provider"],
                model=fallback_config["model"],
                priority=priority,
            )
        )


async def seed_provider_credentials() -> None:
    settings = get_settings()
    if settings.is_production:
        return
    credentials = {
        "openai": settings.openai_api_key,
        "anthropic": settings.anthropic_api_key,
        "gemini": settings.gemini_api_key,
        "groq": settings.groq_api_key,
    }
    base_urls = {
        "anthropic": settings.anthropic_base_url,
        "gemini": settings.gemini_base_url,
        "groq": settings.groq_base_url,
    }

    async with AsyncSessionLocal() as session:
        organization = await ensure_bootstrap_organization(session)
        for provider, api_key in credentials.items():
            if not api_key:
                continue
            existing = await session.scalar(
                select(ProviderCredential).where(
                    ProviderCredential.organization_id == organization.id,
                    ProviderCredential.provider == provider,
                )
            )
            encrypted_api_key = encrypt_provider_secret(api_key)
            if existing:
                existing.encrypted_api_key = encrypted_api_key
                existing.base_url = base_urls.get(provider)
                existing.enabled = True
                continue
            session.add(
                ProviderCredential(
                    organization_id=organization.id,
                    provider=provider,
                    encrypted_api_key=encrypted_api_key,
                    base_url=base_urls.get(provider),
                    enabled=True,
                )
            )
        await session.commit()


async def _ensure_sqlite_saas_columns(conn) -> None:
    if not settings.database_url.startswith("sqlite"):
        return

    def add_missing_columns(sync_conn) -> None:
        inspector = inspect(sync_conn)
        tables = set(inspector.get_table_names())
        if "api_keys" in tables:
            _add_column_if_missing(sync_conn, "api_keys", "organization_id", "VARCHAR(36)")
            _add_column_if_missing(sync_conn, "api_keys", "prefix", "VARCHAR(24) DEFAULT 'dev'")
            _add_column_if_missing(sync_conn, "api_keys", "tokens_per_day", "INTEGER")
            _add_column_if_missing(sync_conn, "api_keys", "monthly_cost_limit_usd", "NUMERIC(12, 6)")
            _add_column_if_missing(sync_conn, "api_keys", "model_allowlist", "TEXT")
            _add_column_if_missing(sync_conn, "api_keys", "provider_allowlist", "TEXT")
            _add_column_if_missing(sync_conn, "api_keys", "created_by_user_id", "VARCHAR(36)")
            _add_column_if_missing(sync_conn, "api_keys", "revoked_at", "DATETIME")
        if "llm_requests" in tables:
            _add_column_if_missing(sync_conn, "llm_requests", "organization_id", "VARCHAR(36)")
            _add_column_if_missing(sync_conn, "llm_requests", "request_id", "VARCHAR(64)")
            _add_column_if_missing(sync_conn, "llm_requests", "billable_cost_usd", "NUMERIC(12, 8) DEFAULT 0")
            _add_column_if_missing(sync_conn, "llm_requests", "redacted_request", "TEXT")
            _add_column_if_missing(sync_conn, "llm_requests", "redacted_response", "TEXT")
        if "provider_attempts" in tables:
            _add_column_if_missing(sync_conn, "provider_attempts", "organization_id", "VARCHAR(36)")
            _add_column_if_missing(sync_conn, "provider_attempts", "request_log_id", "VARCHAR(36)")
        if "model_aliases" in tables:
            _add_column_if_missing(sync_conn, "model_aliases", "routing_strategy", "VARCHAR(40) DEFAULT 'fallback'")
        if "model_fallbacks" in tables:
            _add_column_if_missing(sync_conn, "model_fallbacks", "weight", "INTEGER DEFAULT 100")
        if "organizations" in tables:
            _add_column_if_missing(sync_conn, "organizations", "ip_allowlist", "TEXT")
            _add_column_if_missing(sync_conn, "organizations", "no_log_mode", "BOOLEAN DEFAULT 0")
            _add_column_if_missing(sync_conn, "organizations", "data_retention_days", "INTEGER DEFAULT 90")
            _add_column_if_missing(sync_conn, "organizations", "sso_enabled", "BOOLEAN DEFAULT 0")
        if "users" in tables:
            _add_column_if_missing(sync_conn, "users", "mfa_enabled", "BOOLEAN DEFAULT 0")
            _add_column_if_missing(sync_conn, "users", "mfa_secret_encrypted", "TEXT")
        if "audit_logs" in tables:
            _add_column_if_missing(sync_conn, "audit_logs", "event_hash", "VARCHAR(64)")

    await conn.run_sync(add_missing_columns)


def _add_column_if_missing(sync_conn, table_name: str, column_name: str, ddl_type: str) -> None:
    columns = {column["name"] for column in inspect(sync_conn).get_columns(table_name)}
    if column_name in columns:
        return
    sync_conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {ddl_type}"))

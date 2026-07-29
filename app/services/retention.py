import asyncio
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select

from app.config import get_settings
from app.db.models import AuthSession, LlmRequest, Organization, ProviderAttempt, SecurityToken
from app.db.session import AsyncSessionLocal


async def enforce_data_retention() -> int:
    deleted = 0
    async with AsyncSessionLocal() as session:
        organizations = (await session.scalars(select(Organization))).all()
        for organization in organizations:
            cutoff = datetime.now(UTC) - timedelta(days=organization.data_retention_days)
            attempts = await session.execute(
                delete(ProviderAttempt).where(
                    ProviderAttempt.organization_id == organization.id,
                    ProviderAttempt.created_at < cutoff,
                )
            )
            requests = await session.execute(
                delete(LlmRequest).where(
                    LlmRequest.organization_id == organization.id,
                    LlmRequest.created_at < cutoff,
                )
            )
            deleted += int(attempts.rowcount or 0) + int(requests.rowcount or 0)
        expired_sessions = await session.execute(
            delete(AuthSession).where(AuthSession.expires_at < datetime.now(UTC))
        )
        expired_tokens = await session.execute(
            delete(SecurityToken).where(SecurityToken.expires_at < datetime.now(UTC))
        )
        deleted += int(expired_sessions.rowcount or 0) + int(expired_tokens.rowcount or 0)
        await session.commit()
    return deleted


async def retention_worker() -> None:
    interval = get_settings().retention_cleanup_interval_seconds
    while True:
        await asyncio.sleep(interval)
        await enforce_data_retention()

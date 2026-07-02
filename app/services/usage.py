from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ApiKey, LlmRequest, Organization, ProviderCredential


def money(value: Decimal | int | float | None) -> str:
    if value is None:
        return "0.00000000"
    return f"{Decimal(str(value)):.8f}"


async def usage_summary_for_org(
    session: AsyncSession,
    *,
    organization: Organization,
    days: int,
) -> dict[str, object]:
    since = datetime.now(UTC) - timedelta(days=days)

    total_stmt = select(
        func.count(LlmRequest.id),
        func.coalesce(func.sum(LlmRequest.estimated_cost_usd), 0),
        func.coalesce(func.sum(LlmRequest.input_tokens), 0),
        func.coalesce(func.sum(LlmRequest.output_tokens), 0),
        func.coalesce(func.avg(LlmRequest.latency_ms), 0),
        func.coalesce(func.sum(case((LlmRequest.cache_hit.is_(True), 1), else_=0)), 0),
        func.coalesce(func.sum(case((LlmRequest.status == "error", 1), else_=0)), 0),
    ).where(
        LlmRequest.created_at >= since,
        LlmRequest.organization_id == organization.id,
    )
    total_row = (await session.execute(total_stmt)).one()
    total_requests = int(total_row[0] or 0)
    cache_hits = int(total_row[5] or 0)

    return {
        "organization": {"id": organization.id, "name": organization.name, "slug": organization.slug},
        "range": {"days": days, "since": since.isoformat()},
        "totals": {
            "requests": total_requests,
            "cost_usd": money(total_row[1]),
            "input_tokens": int(total_row[2] or 0),
            "output_tokens": int(total_row[3] or 0),
            "average_latency_ms": round(float(total_row[4] or 0), 2),
            "cache_hit_rate": round(cache_hits / total_requests, 4) if total_requests else 0,
            "error_rate": round(int(total_row[6] or 0) / total_requests, 4) if total_requests else 0,
        },
        "by_team": await _usage_grouped_by(session, since, organization.id, "team"),
        "by_model": await _usage_grouped_by(session, since, organization.id, "model_alias"),
        "by_provider": await _usage_grouped_by(session, since, organization.id, "provider"),
        "by_day": await _usage_by_day(session, since, organization.id),
    }


async def dashboard_summary_for_org(
    session: AsyncSession,
    *,
    organization: Organization,
    days: int,
) -> dict[str, object]:
    usage = await usage_summary_for_org(session, organization=organization, days=days)
    api_keys = (
        await session.execute(
            select(ApiKey).where(ApiKey.organization_id == organization.id).order_by(ApiKey.created_at.desc())
        )
    ).scalars().all()
    credentials = (
        await session.execute(
            select(ProviderCredential)
            .where(ProviderCredential.organization_id == organization.id)
            .order_by(ProviderCredential.provider)
        )
    ).scalars().all()

    return {
        **usage,
        "api_keys": [
            {
                "id": key.id,
                "name": key.name,
                "team": key.team,
                "prefix": key.prefix,
                "enabled": key.enabled and key.revoked_at is None,
                "requests_per_minute": key.requests_per_minute,
                "requests_per_day": key.requests_per_day,
                "daily_cost_limit_usd": money(key.daily_cost_limit_usd),
                "created_at": key.created_at.isoformat(),
            }
            for key in api_keys
        ],
        "providers": [
            {
                "provider": credential.provider,
                "enabled": credential.enabled,
                "base_url": credential.base_url,
                "configured": bool(credential.encrypted_api_key),
                "updated_at": credential.updated_at.isoformat(),
            }
            for credential in credentials
        ],
    }


async def _usage_grouped_by(
    session: AsyncSession,
    since: datetime,
    organization_id: str,
    dimension: str,
) -> list[dict[str, object]]:
    if dimension == "team":
        label_column = ApiKey.team
        stmt = (
            select(
                label_column,
                func.count(LlmRequest.id),
                func.coalesce(func.sum(LlmRequest.estimated_cost_usd), 0),
                func.coalesce(func.sum(LlmRequest.input_tokens), 0),
                func.coalesce(func.sum(LlmRequest.output_tokens), 0),
                func.coalesce(func.avg(LlmRequest.latency_ms), 0),
            )
            .join(ApiKey, ApiKey.id == LlmRequest.api_key_id)
            .where(
                LlmRequest.created_at >= since,
                LlmRequest.organization_id == organization_id,
            )
            .group_by(label_column)
            .order_by(func.count(LlmRequest.id).desc())
        )
    else:
        label_column = getattr(LlmRequest, dimension)
        stmt = (
            select(
                label_column,
                func.count(LlmRequest.id),
                func.coalesce(func.sum(LlmRequest.estimated_cost_usd), 0),
                func.coalesce(func.sum(LlmRequest.input_tokens), 0),
                func.coalesce(func.sum(LlmRequest.output_tokens), 0),
                func.coalesce(func.avg(LlmRequest.latency_ms), 0),
            )
            .where(
                LlmRequest.created_at >= since,
                LlmRequest.organization_id == organization_id,
            )
            .group_by(label_column)
            .order_by(func.count(LlmRequest.id).desc())
        )

    rows = (await session.execute(stmt)).all()
    return [
        {
            dimension: row[0],
            "requests": int(row[1] or 0),
            "cost_usd": money(row[2]),
            "input_tokens": int(row[3] or 0),
            "output_tokens": int(row[4] or 0),
            "average_latency_ms": round(float(row[5] or 0), 2),
        }
        for row in rows
    ]


async def _usage_by_day(session: AsyncSession, since: datetime, organization_id: str) -> list[dict[str, object]]:
    day_expr = func.date(LlmRequest.created_at)
    stmt = (
        select(
            day_expr,
            func.count(LlmRequest.id),
            func.coalesce(func.sum(LlmRequest.estimated_cost_usd), 0),
        )
        .where(
            LlmRequest.created_at >= since,
            LlmRequest.organization_id == organization_id,
        )
        .group_by(day_expr)
        .order_by(day_expr)
    )

    rows = (await session.execute(stmt)).all()
    return [
        {
            "date": str(row[0]),
            "requests": int(row[1] or 0),
            "cost_usd": money(row[2]),
        }
        for row in rows
    ]

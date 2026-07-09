import csv
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from io import StringIO

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ApiKey, LlmRequest, Organization, ProviderCredential, UsageRollup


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
        func.coalesce(func.sum(LlmRequest.billable_cost_usd), 0),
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
    provider_cost = Decimal(str(total_row[1] or 0))
    billable_cost = Decimal(str(total_row[2] or 0))
    gross_margin = billable_cost - provider_cost
    cache_hits = int(total_row[6] or 0)

    return {
        "organization": {"id": organization.id, "name": organization.name, "slug": organization.slug},
        "range": {"days": days, "since": since.isoformat()},
        "totals": {
            "requests": total_requests,
            "cost_usd": money(provider_cost),
            "provider_cost_usd": money(provider_cost),
            "billable_cost_usd": money(billable_cost),
            "gross_margin_usd": money(gross_margin),
            "gross_margin_rate": margin_rate(gross_margin, billable_cost),
            "input_tokens": int(total_row[3] or 0),
            "output_tokens": int(total_row[4] or 0),
            "average_latency_ms": round(float(total_row[5] or 0), 2),
            "cache_hit_rate": round(cache_hits / total_requests, 4) if total_requests else 0,
            "error_rate": round(int(total_row[7] or 0) / total_requests, 4) if total_requests else 0,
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
                "model_allowlist": _parse_json_list(key.model_allowlist),
                "provider_allowlist": _parse_json_list(key.provider_allowlist),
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
                func.coalesce(func.sum(LlmRequest.billable_cost_usd), 0),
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
                func.coalesce(func.sum(LlmRequest.billable_cost_usd), 0),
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
    grouped = []
    for row in rows:
        provider_cost = Decimal(str(row[2] or 0))
        billable_cost = Decimal(str(row[3] or 0))
        gross_margin = billable_cost - provider_cost
        grouped.append({
            dimension: row[0],
            "requests": int(row[1] or 0),
            "cost_usd": money(provider_cost),
            "provider_cost_usd": money(provider_cost),
            "billable_cost_usd": money(billable_cost),
            "gross_margin_usd": money(gross_margin),
            "gross_margin_rate": margin_rate(gross_margin, billable_cost),
            "input_tokens": int(row[4] or 0),
            "output_tokens": int(row[5] or 0),
            "average_latency_ms": round(float(row[6] or 0), 2),
        })
    return grouped


async def _usage_by_day(session: AsyncSession, since: datetime, organization_id: str) -> list[dict[str, object]]:
    day_expr = func.date(LlmRequest.created_at)
    stmt = (
        select(
            day_expr,
            func.count(LlmRequest.id),
            func.coalesce(func.sum(LlmRequest.estimated_cost_usd), 0),
            func.coalesce(func.sum(LlmRequest.billable_cost_usd), 0),
        )
        .where(
            LlmRequest.created_at >= since,
            LlmRequest.organization_id == organization_id,
        )
        .group_by(day_expr)
        .order_by(day_expr)
    )

    rows = (await session.execute(stmt)).all()
    by_day = []
    for row in rows:
        provider_cost = Decimal(str(row[2] or 0))
        billable_cost = Decimal(str(row[3] or 0))
        by_day.append({
            "date": str(row[0]),
            "requests": int(row[1] or 0),
            "cost_usd": money(provider_cost),
            "provider_cost_usd": money(provider_cost),
            "billable_cost_usd": money(billable_cost),
            "gross_margin_usd": money(billable_cost - provider_cost),
        })
    return by_day


async def list_usage_rollups(
    session: AsyncSession,
    *,
    organization_id: str,
    period: str,
    limit: int,
) -> list[UsageRollup]:
    rows = (
        await session.scalars(
            select(UsageRollup)
            .where(UsageRollup.organization_id == organization_id, UsageRollup.period == period)
            .order_by(UsageRollup.period_start.desc())
            .limit(limit)
        )
    ).all()
    return list(rows)


async def recompute_usage_rollups(
    session: AsyncSession,
    *,
    organization_id: str,
    period: str,
    lookback: int,
) -> list[UsageRollup]:
    if period not in {"daily", "monthly"}:
        raise ValueError("period must be daily or monthly")

    anchors = _period_anchors(period=period, lookback=lookback)
    rollups = []
    for anchor in anchors:
        period_start, period_end = period_bounds(period, anchor)
        row = (
            await session.execute(
                select(
                    func.count(LlmRequest.id),
                    func.coalesce(func.sum(LlmRequest.input_tokens), 0),
                    func.coalesce(func.sum(LlmRequest.output_tokens), 0),
                    func.coalesce(func.sum(LlmRequest.estimated_cost_usd), 0),
                    func.coalesce(func.sum(LlmRequest.billable_cost_usd), 0),
                    func.coalesce(func.sum(case((LlmRequest.cache_hit.is_(True), 1), else_=0)), 0),
                    func.coalesce(func.sum(case((LlmRequest.status == "error", 1), else_=0)), 0),
                ).where(
                    LlmRequest.organization_id == organization_id,
                    LlmRequest.created_at >= period_start,
                    LlmRequest.created_at < period_end,
                )
            )
        ).one()
        rollup = await session.scalar(
            select(UsageRollup).where(
                UsageRollup.organization_id == organization_id,
                UsageRollup.period == period,
                UsageRollup.period_start == period_start,
            )
        )
        if not rollup:
            rollup = UsageRollup(
                organization_id=organization_id,
                period=period,
                period_start=period_start,
                period_end=period_end,
            )
            session.add(rollup)
        rollup.period_end = period_end
        rollup.requests = int(row[0] or 0)
        rollup.input_tokens = int(row[1] or 0)
        rollup.output_tokens = int(row[2] or 0)
        rollup.provider_cost_usd = Decimal(str(row[3] or 0))
        rollup.billable_cost_usd = Decimal(str(row[4] or 0))
        rollup.cache_hits = int(row[5] or 0)
        rollup.errors = int(row[6] or 0)
        rollups.append(rollup)

    await session.commit()
    return list(reversed(rollups))


async def usage_export_csv(
    session: AsyncSession,
    *,
    organization_id: str,
    days: int,
) -> str:
    since = datetime.now(UTC) - timedelta(days=days)
    rows = (
        await session.execute(
            select(
                LlmRequest.created_at,
                LlmRequest.request_id,
                ApiKey.name,
                ApiKey.team,
                LlmRequest.model_alias,
                LlmRequest.provider,
                LlmRequest.provider_model,
                LlmRequest.input_tokens,
                LlmRequest.output_tokens,
                LlmRequest.estimated_cost_usd,
                LlmRequest.billable_cost_usd,
                LlmRequest.cache_hit,
                LlmRequest.fallback_used,
                LlmRequest.status,
                LlmRequest.latency_ms,
            )
            .join(ApiKey, ApiKey.id == LlmRequest.api_key_id)
            .where(LlmRequest.organization_id == organization_id, LlmRequest.created_at >= since)
            .order_by(LlmRequest.created_at.desc())
        )
    ).all()
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "created_at",
            "request_id",
            "api_key_name",
            "team",
            "model_alias",
            "provider",
            "provider_model",
            "input_tokens",
            "output_tokens",
            "provider_cost_usd",
            "billable_cost_usd",
            "gross_margin_usd",
            "cache_hit",
            "fallback_used",
            "status",
            "latency_ms",
        ]
    )
    for row in rows:
        provider_cost = Decimal(str(row[9] or 0))
        billable_cost = Decimal(str(row[10] or 0))
        writer.writerow(
            [
                row[0].isoformat(),
                row[1] or "",
                row[2],
                row[3],
                row[4],
                row[5],
                row[6],
                row[7],
                row[8],
                money(provider_cost),
                money(billable_cost),
                money(billable_cost - provider_cost),
                row[11],
                row[12],
                row[13],
                row[14],
            ]
        )
    return output.getvalue()


async def gross_margin_by_org(session: AsyncSession, *, days: int) -> list[dict[str, object]]:
    since = datetime.now(UTC) - timedelta(days=days)
    rows = (
        await session.execute(
            select(
                Organization.id,
                Organization.name,
                Organization.slug,
                Organization.plan,
                func.count(LlmRequest.id),
                func.coalesce(func.sum(LlmRequest.estimated_cost_usd), 0),
                func.coalesce(func.sum(LlmRequest.billable_cost_usd), 0),
            )
            .join(LlmRequest, LlmRequest.organization_id == Organization.id, isouter=True)
            .where((LlmRequest.created_at >= since) | (LlmRequest.id.is_(None)))
            .group_by(Organization.id, Organization.name, Organization.slug, Organization.plan)
            .order_by(func.coalesce(func.sum(LlmRequest.billable_cost_usd), 0).desc())
        )
    ).all()
    data = []
    for row in rows:
        provider_cost = Decimal(str(row[5] or 0))
        billable_cost = Decimal(str(row[6] or 0))
        gross_margin = billable_cost - provider_cost
        data.append(
            {
                "organization_id": row[0],
                "name": row[1],
                "slug": row[2],
                "plan": row[3],
                "requests": int(row[4] or 0),
                "provider_cost_usd": money(provider_cost),
                "billable_cost_usd": money(billable_cost),
                "gross_margin_usd": money(gross_margin),
                "gross_margin_rate": margin_rate(gross_margin, billable_cost),
            }
        )
    return data


def usage_rollup_response(rollup: UsageRollup) -> dict[str, object]:
    gross_margin = Decimal(str(rollup.billable_cost_usd)) - Decimal(str(rollup.provider_cost_usd))
    return {
        "id": rollup.id,
        "period": rollup.period,
        "period_start": rollup.period_start.isoformat(),
        "period_end": rollup.period_end.isoformat(),
        "requests": rollup.requests,
        "input_tokens": rollup.input_tokens,
        "output_tokens": rollup.output_tokens,
        "provider_cost_usd": money(rollup.provider_cost_usd),
        "billable_cost_usd": money(rollup.billable_cost_usd),
        "gross_margin_usd": money(gross_margin),
        "gross_margin_rate": margin_rate(gross_margin, Decimal(str(rollup.billable_cost_usd))),
        "cache_hits": rollup.cache_hits,
        "errors": rollup.errors,
    }


def margin_rate(gross_margin: Decimal, billable_cost: Decimal) -> float:
    if billable_cost == 0:
        return 0
    return round(float(gross_margin / billable_cost), 4)


def period_bounds(period: str, anchor: datetime) -> tuple[datetime, datetime]:
    if period == "daily":
        start = anchor.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        return start, start + timedelta(days=1)
    if period == "monthly":
        start = anchor.astimezone(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        if start.month == 12:
            return start, start.replace(year=start.year + 1, month=1)
        return start, start.replace(month=start.month + 1)
    raise ValueError("period must be daily or monthly")


def _period_anchors(*, period: str, lookback: int) -> list[datetime]:
    now = datetime.now(UTC)
    if period == "daily":
        return [now - timedelta(days=offset) for offset in range(lookback)]

    anchors = []
    year = now.year
    month = now.month
    for _ in range(lookback):
        anchors.append(now.replace(year=year, month=month, day=1))
        month -= 1
        if month == 0:
            month = 12
            year -= 1
    return anchors


def _parse_json_list(value: str | None) -> list[str]:
    if not value:
        return []
    import json

    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return [item.strip() for item in value.split(",") if item.strip()]
    if not isinstance(parsed, list):
        return []
    return [str(item).strip() for item in parsed if str(item).strip()]

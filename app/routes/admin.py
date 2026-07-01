from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from fastapi import APIRouter, Depends, Query
from fastapi.responses import HTMLResponse
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.admin_auth import require_admin_api_key
from app.config import get_settings
from app.db.models import ApiKey, LlmRequest, Organization, ProviderRate
from app.db.session import get_db_session

router = APIRouter(prefix="/admin")


@router.get("/")
async def dashboard_ui() -> HTMLResponse:
    template_path = Path(__file__).parent.parent / "templates" / "dashboard.html"
    return HTMLResponse(content=template_path.read_text(), status_code=200)


def _money(value: Decimal | int | float | None) -> str:
    if value is None:
        return "0.00000000"
    return f"{Decimal(str(value)):.8f}"


@router.get("/usage", dependencies=[Depends(require_admin_api_key)])
async def usage_summary(
    days: int = Query(default=7, ge=1, le=365),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, object]:
    since = datetime.now(UTC) - timedelta(days=days)
    organization = await _get_admin_organization(session)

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
            "cost_usd": _money(total_row[1]),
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


@router.get("/rates", dependencies=[Depends(require_admin_api_key)])
async def provider_rates(session: AsyncSession = Depends(get_db_session)) -> dict[str, object]:
    result = await session.execute(
        select(ProviderRate).order_by(ProviderRate.provider, ProviderRate.model)
    )
    return {
        "data": [
            {
                "provider": rate.provider,
                "model": rate.model,
                "input_rate_per_1m": _money(rate.input_rate_per_1m),
                "output_rate_per_1m": _money(rate.output_rate_per_1m),
                "effective_from": rate.effective_from.isoformat(),
            }
            for rate in result.scalars()
        ]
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
            "cost_usd": _money(row[2]),
            "input_tokens": int(row[3] or 0),
            "output_tokens": int(row[4] or 0),
            "average_latency_ms": round(float(row[5] or 0), 2),
        }
        for row in rows
    ]


async def _usage_by_day(
    session: AsyncSession,
    since: datetime,
    organization_id: str,
) -> list[dict[str, object]]:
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
            "cost_usd": _money(row[2]),
        }
        for row in rows
    ]


async def _get_admin_organization(session: AsyncSession) -> Organization:
    settings = get_settings()
    organization = await session.scalar(
        select(Organization).where(Organization.slug == settings.bootstrap_organization_slug)
    )
    if not organization:
        organization = await session.scalar(select(Organization).order_by(Organization.created_at.asc()))
    if not organization:
        raise RuntimeError("No organization has been initialized")
    return organization

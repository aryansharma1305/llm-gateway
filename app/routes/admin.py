from pathlib import Path

from fastapi import APIRouter, Depends, Query
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.admin_auth import require_admin_api_key
from app.config import get_settings
from app.db.models import Organization, ProviderRate
from app.db.session import get_db_session
from app.services.usage import gross_margin_by_org, money, usage_summary_for_org

router = APIRouter(prefix="/admin")


@router.get("/")
async def dashboard_ui() -> HTMLResponse:
    template_path = Path(__file__).parent.parent / "templates" / "dashboard.html"
    return HTMLResponse(content=template_path.read_text(), status_code=200)


@router.get("/usage", dependencies=[Depends(require_admin_api_key)])
async def usage_summary(
    days: int = Query(default=7, ge=1, le=365),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, object]:
    organization = await _get_admin_organization(session)
    return await usage_summary_for_org(session, organization=organization, days=days)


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
                "input_rate_per_1m": money(rate.input_rate_per_1m),
                "output_rate_per_1m": money(rate.output_rate_per_1m),
                "effective_from": rate.effective_from.isoformat(),
            }
            for rate in result.scalars()
        ]
    }


@router.get("/margins", dependencies=[Depends(require_admin_api_key)])
async def margin_summary(
    days: int = Query(default=30, ge=1, le=365),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, object]:
    return {"days": days, "data": await gross_margin_by_org(session, days=days)}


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

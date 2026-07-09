from fastapi import APIRouter, Depends, Query
from fastapi.responses import RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Organization, User
from app.db.session import get_db_session
from app.saas_auth import get_current_user, require_org_membership
from app.saas_schemas import UsageRollupResponse
from app.services.usage import (
    dashboard_summary_for_org,
    list_usage_rollups,
    recompute_usage_rollups,
    usage_export_csv,
    usage_rollup_response,
    usage_summary_for_org,
)

router = APIRouter()


@router.get("/dashboard/")
async def customer_dashboard_ui() -> RedirectResponse:
    return RedirectResponse(url="http://127.0.0.1:3000", status_code=307)


@router.get("/orgs/{organization_id}/usage")
async def org_usage(
    organization_id: str,
    days: int = Query(default=7, ge=1, le=365),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, object]:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin", "developer", "viewer"),
    )
    organization = await _get_organization(session, organization_id)
    return await usage_summary_for_org(session, organization=organization, days=days)


@router.get("/orgs/{organization_id}/usage/rollups")
async def org_usage_rollups(
    organization_id: str,
    period: str = Query(default="daily", pattern="^(daily|monthly)$"),
    limit: int = Query(default=30, ge=1, le=365),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, list[UsageRollupResponse]]:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin", "developer", "viewer"),
    )
    rows = await list_usage_rollups(session, organization_id=organization_id, period=period, limit=limit)
    return {"data": [UsageRollupResponse(**usage_rollup_response(row)) for row in rows]}


@router.post("/orgs/{organization_id}/usage/rollups/recompute")
async def recompute_org_usage_rollups(
    organization_id: str,
    period: str = Query(default="daily", pattern="^(daily|monthly)$"),
    lookback: int = Query(default=30, ge=1, le=365),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, list[UsageRollupResponse]]:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin", "developer"),
    )
    rows = await recompute_usage_rollups(
        session,
        organization_id=organization_id,
        period=period,
        lookback=lookback,
    )
    return {"data": [UsageRollupResponse(**usage_rollup_response(row)) for row in rows]}


@router.get("/orgs/{organization_id}/usage/export")
async def export_org_usage(
    organization_id: str,
    days: int = Query(default=30, ge=1, le=365),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin", "developer", "viewer"),
    )
    csv_body = await usage_export_csv(session, organization_id=organization_id, days=days)
    filename = f"usage-{organization_id[:8]}-{days}d.csv"
    return Response(
        content=csv_body,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/orgs/{organization_id}/dashboard-summary")
async def org_dashboard_summary(
    organization_id: str,
    days: int = Query(default=7, ge=1, le=365),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, object]:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin", "developer", "viewer"),
    )
    organization = await _get_organization(session, organization_id)
    return await dashboard_summary_for_org(session, organization=organization, days=days)


async def _get_organization(session: AsyncSession, organization_id: str) -> Organization:
    organization = await session.scalar(select(Organization).where(Organization.id == organization_id))
    if organization is None:
        raise RuntimeError("Organization membership exists but organization row is missing")
    return organization

from fastapi import APIRouter, Depends, Query
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Organization, User
from app.db.session import get_db_session
from app.saas_auth import get_current_user, require_org_membership
from app.services.usage import dashboard_summary_for_org, usage_summary_for_org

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

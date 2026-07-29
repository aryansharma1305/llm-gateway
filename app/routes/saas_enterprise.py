import json
import csv
import io

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AuditLog, Organization, User
from app.db.session import get_db_session
from app.saas_auth import get_current_user, require_org_membership
from app.saas_schemas import AuditLogResponse, EnterpriseSettingsRequest, EnterpriseSettingsResponse

router = APIRouter()


@router.get("/orgs/{organization_id}/enterprise/settings", response_model=EnterpriseSettingsResponse)
async def get_enterprise_settings(
    organization_id: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> EnterpriseSettingsResponse:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin"),
    )
    organization = await session.scalar(select(Organization).where(Organization.id == organization_id))
    return _settings_response(organization)


@router.put("/orgs/{organization_id}/enterprise/settings", response_model=EnterpriseSettingsResponse)
async def update_enterprise_settings(
    organization_id: str,
    payload: EnterpriseSettingsRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> EnterpriseSettingsResponse:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin"),
    )
    organization = await session.scalar(select(Organization).where(Organization.id == organization_id))
    organization.ip_allowlist = json.dumps(payload.ip_allowlist, separators=(",", ":"))
    organization.no_log_mode = payload.no_log_mode
    organization.data_retention_days = payload.data_retention_days
    organization.sso_enabled = payload.sso_enabled
    session.add(
        AuditLog(
            organization_id=organization_id,
            user_id=user.id,
            action="enterprise_settings.updated",
            resource_type="organization",
            resource_id=organization_id,
            metadata_json=json.dumps(payload.model_dump(), separators=(",", ":")),
        )
    )
    await session.commit()
    return _settings_response(organization)


@router.get("/orgs/{organization_id}/audit-logs")
async def list_audit_logs(
    organization_id: str,
    limit: int = Query(default=100, ge=1, le=500),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, list[AuditLogResponse]]:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin"),
    )
    rows = (
        await session.scalars(
            select(AuditLog)
            .where(AuditLog.organization_id == organization_id)
            .order_by(AuditLog.created_at.desc())
            .limit(limit)
        )
    ).all()
    return {"data": [_audit_response(row) for row in rows]}


@router.get("/orgs/{organization_id}/audit-logs/export")
async def export_audit_logs(
    organization_id: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> StreamingResponse:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin"),
    )
    rows = (
        await session.scalars(
            select(AuditLog)
            .where(AuditLog.organization_id == organization_id)
            .order_by(AuditLog.created_at.asc())
            .limit(50_000)
        )
    ).all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(("id", "created_at", "user_id", "action", "resource_type", "resource_id", "event_hash"))
    for row in rows:
        writer.writerow(
            (
                row.id,
                row.created_at.isoformat(),
                row.user_id or "",
                row.action,
                row.resource_type,
                row.resource_id or "",
                row.event_hash or "",
            )
        )
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="audit-{organization_id}.csv"'},
    )


def _settings_response(organization: Organization) -> EnterpriseSettingsResponse:
    return EnterpriseSettingsResponse(
        organization_id=organization.id,
        ip_allowlist=_parse_json_list(organization.ip_allowlist),
        no_log_mode=organization.no_log_mode,
        data_retention_days=organization.data_retention_days,
        sso_enabled=organization.sso_enabled,
    )


def _audit_response(audit: AuditLog) -> AuditLogResponse:
    metadata = {}
    if audit.metadata_json:
        try:
            metadata = json.loads(audit.metadata_json)
        except json.JSONDecodeError:
            metadata = {}
    return AuditLogResponse(
        id=audit.id,
        user_id=audit.user_id,
        action=audit.action,
        resource_type=audit.resource_type,
        resource_id=audit.resource_id,
        metadata=metadata,
        created_at=audit.created_at.isoformat(),
    )


def _parse_json_list(value: str | None) -> list[str]:
    if not value:
        return []
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return [item.strip() for item in value.split(",") if item.strip()]
    if not isinstance(parsed, list):
        return []
    return [str(item).strip() for item in parsed if str(item).strip()]

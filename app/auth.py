import json

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ApiKey, Organization
from app.db.session import get_db_session, hash_api_key
from app.services.billing import ensure_gateway_billing_access


async def get_current_api_key(
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> ApiKey:
    authorization = request.headers.get("Authorization", "")
    scheme, _, raw_key = authorization.partition(" ")

    if scheme.lower() != "bearer" or not raw_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header",
        )

    api_key = await session.scalar(select(ApiKey).where(ApiKey.key_hash == hash_api_key(raw_key)))
    if not api_key or not api_key.enabled or api_key.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unknown or disabled API key",
        )

    organization = await session.scalar(select(Organization).where(Organization.id == api_key.organization_id))
    if not organization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key is not attached to an organization",
        )
    _enforce_ip_allowlist(request, organization)
    await ensure_gateway_billing_access(session, organization)

    request.state.api_key = api_key
    request.state.organization = organization
    request.state.organization_id = organization.id
    return api_key


def _enforce_ip_allowlist(request: Request, organization: Organization) -> None:
    allowed_ips = _parse_ip_allowlist(organization.ip_allowlist)
    if not allowed_ips:
        return
    forwarded_for = request.headers.get("x-forwarded-for", "")
    client_ip = forwarded_for.split(",")[0].strip() if forwarded_for else (request.client.host if request.client else "")
    if client_ip not in allowed_ips:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Client IP is not allowed for this organization",
        )


def _parse_ip_allowlist(value: str | None) -> list[str]:
    if not value:
        return []
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return [item.strip() for item in value.split(",") if item.strip()]
    if not isinstance(parsed, list):
        return []
    return [str(item).strip() for item in parsed if str(item).strip()]

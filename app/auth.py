import json
import ipaddress

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ApiKey, Organization
from app.db.session import get_db_session, hash_api_key
from app.services.billing import ensure_gateway_billing_access
from app.security_controls import client_ip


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
    address = client_ip(request)
    try:
        parsed_address = ipaddress.ip_address(address)
        is_allowed = any(
            parsed_address in ipaddress.ip_network(item, strict=False)
            for item in allowed_ips
        )
    except ValueError:
        is_allowed = False
    if not is_allowed:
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

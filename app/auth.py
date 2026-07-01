from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ApiKey, Organization
from app.db.session import get_db_session, hash_api_key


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

    request.state.api_key = api_key
    request.state.organization = organization
    request.state.organization_id = organization.id
    return api_key

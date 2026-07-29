from collections.abc import Sequence
from datetime import UTC, datetime
import secrets

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.models import AuthSession, OrganizationMember, User
from app.db.session import get_db_session
from app.security import hash_token


async def get_current_user(
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> User:
    authorization = request.headers.get("Authorization", "")
    scheme, _, bearer_token = authorization.partition(" ")
    cookie_token = request.cookies.get(get_settings().auth_cookie_name)
    explicit_bearer = bearer_token if scheme.lower() == "bearer" else ""
    token = explicit_bearer or cookie_token or ""
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )

    row = (
        await session.execute(
            select(AuthSession, User)
            .join(User, User.id == AuthSession.user_id)
            .where(
                AuthSession.token_hash == hash_token(token),
                AuthSession.revoked_at.is_(None),
                AuthSession.expires_at > datetime.now(UTC),
            )
        )
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session",
        )
    auth_session, user = row

    if cookie_token and not explicit_bearer and request.method not in {"GET", "HEAD", "OPTIONS"}:
        csrf_token = request.headers.get("x-csrf-token", "")
        csrf_cookie = request.cookies.get(get_settings().csrf_cookie_name, "")
        if not csrf_token or not csrf_cookie or csrf_token != csrf_cookie:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF validation failed")
        if not secrets.compare_digest(auth_session.csrf_hash, hash_token(csrf_token)):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF validation failed")

    auth_session.last_seen_at = datetime.now(UTC)
    request.state.user = user
    request.state.auth_session = auth_session
    request.state.auth_method = "bearer" if explicit_bearer else "cookie"
    return user


async def require_org_membership(
    *,
    organization_id: str,
    user: User,
    session: AsyncSession,
    allowed_roles: Sequence[str],
) -> OrganizationMember:
    membership = await session.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == organization_id,
            OrganizationMember.user_id == user.id,
        )
    )
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found",
        )
    if membership.role not in allowed_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient organization role",
        )
    return membership

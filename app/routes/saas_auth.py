import re
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Organization, OrganizationInvite, OrganizationMember, User
from app.db.session import get_db_session
from app.saas_auth import get_current_user, require_org_membership
from app.saas_schemas import (
    AuthTokenResponse,
    InviteAcceptRequest,
    InviteCreateRequest,
    InviteCreateResponse,
    LoginRequest,
    SignupRequest,
)
from app.security import create_access_token, generate_invite_token, hash_invite_token, hash_password, verify_password

router = APIRouter()


@router.post("/auth/signup", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
async def signup(payload: SignupRequest, session: AsyncSession = Depends(get_db_session)) -> AuthTokenResponse:
    email = _normalize_email(payload.email)
    if await session.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered")

    organization = Organization(
        name=payload.organization_name.strip(),
        slug=await _unique_slug(session, payload.organization_name),
        plan="free",
        billing_status="trialing",
    )
    user = User(
        email=email,
        password_hash=hash_password(payload.password),
        name=payload.name.strip(),
        email_verified=False,
    )
    session.add_all([organization, user])
    await session.flush()
    session.add(
        OrganizationMember(
            organization_id=organization.id,
            user_id=user.id,
            role="owner",
        )
    )
    await session.commit()
    return await _auth_response(session, user)


@router.post("/auth/login", response_model=AuthTokenResponse)
async def login(payload: LoginRequest, session: AsyncSession = Depends(get_db_session)) -> AuthTokenResponse:
    email = _normalize_email(payload.email)
    user = await session.scalar(select(User).where(User.email == email))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    return await _auth_response(session, user)


@router.get("/auth/me")
async def me(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, object]:
    response = await _auth_response(session, user)
    return {"user": response.user, "organizations": response.organizations}


@router.post("/orgs/{organization_id}/invites", response_model=InviteCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_invite(
    organization_id: str,
    payload: InviteCreateRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> InviteCreateResponse:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin"),
    )
    email = _normalize_email(payload.email)
    if await _user_is_member(session, organization_id=organization_id, email=email):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="User is already a member")

    raw_token = generate_invite_token()
    existing = await session.scalar(
        select(OrganizationInvite).where(
            OrganizationInvite.organization_id == organization_id,
            OrganizationInvite.email == email,
            OrganizationInvite.accepted_at.is_(None),
        )
    )
    if existing:
        existing.role = payload.role
        existing.token_hash = hash_invite_token(raw_token)
        invite = existing
    else:
        invite = OrganizationInvite(
            organization_id=organization_id,
            email=email,
            role=payload.role,
            token_hash=hash_invite_token(raw_token),
            invited_by_user_id=user.id,
        )
        session.add(invite)

    await session.commit()
    return InviteCreateResponse(id=invite.id, email=email, role=payload.role, invite_token=raw_token)


@router.post("/auth/accept-invite", response_model=AuthTokenResponse)
async def accept_invite(
    payload: InviteAcceptRequest,
    session: AsyncSession = Depends(get_db_session),
) -> AuthTokenResponse:
    invite = await session.scalar(
        select(OrganizationInvite).where(
            OrganizationInvite.token_hash == hash_invite_token(payload.invite_token),
            OrganizationInvite.accepted_at.is_(None),
        )
    )
    if not invite:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invite not found or already accepted")

    user = await session.scalar(select(User).where(User.email == invite.email))
    if not user:
        user = User(
            email=invite.email,
            password_hash=hash_password(payload.password),
            name=payload.name.strip(),
            email_verified=True,
        )
        session.add(user)
        await session.flush()
    elif not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    if not await session.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == invite.organization_id,
            OrganizationMember.user_id == user.id,
        )
    ):
        session.add(
            OrganizationMember(
                organization_id=invite.organization_id,
                user_id=user.id,
                role=invite.role,
            )
        )
    invite.accepted_at = datetime.now(UTC)
    await session.commit()
    return await _auth_response(session, user)


@router.get("/orgs/{organization_id}/members")
async def list_members(
    organization_id: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, object]:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin", "developer", "viewer"),
    )
    rows = (
        await session.execute(
            select(User, OrganizationMember)
            .join(OrganizationMember, OrganizationMember.user_id == User.id)
            .where(OrganizationMember.organization_id == organization_id)
            .order_by(User.email)
        )
    ).all()
    return {
        "data": [
            {
                "id": member_user.id,
                "email": member_user.email,
                "name": member_user.name,
                "role": membership.role,
            }
            for member_user, membership in rows
        ]
    }


async def _auth_response(session: AsyncSession, user: User) -> AuthTokenResponse:
    rows = (
        await session.execute(
            select(Organization, OrganizationMember)
            .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
            .where(OrganizationMember.user_id == user.id)
            .order_by(Organization.created_at)
        )
    ).all()
    return AuthTokenResponse(
        access_token=create_access_token(user.id),
        user={"id": user.id, "email": user.email, "name": user.name, "email_verified": user.email_verified},
        organizations=[
            {"id": org.id, "name": org.name, "slug": org.slug, "role": membership.role}
            for org, membership in rows
        ],
    )


async def _user_is_member(session: AsyncSession, *, organization_id: str, email: str) -> bool:
    return (
        await session.scalar(
            select(OrganizationMember.id)
            .join(User, User.id == OrganizationMember.user_id)
            .where(OrganizationMember.organization_id == organization_id, User.email == email)
        )
    ) is not None


async def _unique_slug(session: AsyncSession, name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "org"
    slug = base
    while await session.scalar(select(Organization).where(Organization.slug == slug)):
        slug = f"{base}-{uuid4().hex[:6]}"
    return slug


def _normalize_email(email: str) -> str:
    normalized = email.strip().lower()
    if "@" not in normalized or normalized.startswith("@") or normalized.endswith("@"):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Invalid email address")
    return normalized

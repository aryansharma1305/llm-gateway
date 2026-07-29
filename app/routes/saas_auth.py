import re
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from redis.asyncio import Redis
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.models import AuthSession, Organization, OrganizationInvite, OrganizationMember, SecurityToken, User
from app.db.session import get_db_session
from app.redis_client import get_redis
from app.saas_auth import get_current_user, require_org_membership
from app.saas_schemas import (
    AuthTokenResponse,
    EmailTokenRequest,
    InviteAcceptRequest,
    InviteCreateRequest,
    InviteCreateResponse,
    LoginRequest,
    MfaCodeRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    SignupRequest,
)
from app.security import (
    generate_csrf_token,
    generate_invite_token,
    generate_security_token,
    generate_session_token,
    hash_invite_token,
    hash_password,
    hash_token,
    session_expiry,
    validate_password,
    verify_password,
)
from app.security_controls import client_ip, enforce_rate_limit
from app.services.mfa import (
    decrypt_mfa_secret,
    encrypt_mfa_secret,
    generate_mfa_secret,
    provisioning_uri,
    verify_totp,
)
from app.services.security_email import send_password_reset_email, send_verification_email

router = APIRouter()


@router.post("/auth/signup", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
async def signup(
    payload: SignupRequest,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_db_session),
    redis: Redis = Depends(get_redis),
) -> AuthTokenResponse:
    await _limit_auth(redis, request, "signup", payload.email, 5, 3600)
    email = _normalize_email(payload.email)
    if await session.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered")

    organization = Organization(
        name=payload.organization_name.strip(),
        slug=await _unique_slug(session, payload.organization_name),
        plan="free",
        billing_status="trialing",
    )
    try:
        validate_password(payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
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
    verification_token = await _create_security_token(
        session,
        user.id,
        "verify",
        get_settings().email_token_ttl_seconds,
    )
    await session.commit()
    background_tasks.add_task(send_verification_email, user.email, verification_token)
    if get_settings().require_email_verification:
        return await _auth_response(session, user)
    return await _start_session(session, user, response)


@router.post("/auth/login", response_model=AuthTokenResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
    redis: Redis = Depends(get_redis),
) -> AuthTokenResponse:
    await _limit_auth(redis, request, "login", payload.email, 10, 900)
    email = _normalize_email(payload.email)
    user = await session.scalar(select(User).where(User.email == email))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    if get_settings().require_email_verification and not user.email_verified:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Email verification required")
    if user.mfa_enabled:
        if not payload.mfa_code or not user.mfa_secret_encrypted:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="MFA code required")
        if not verify_totp(decrypt_mfa_secret(user.mfa_secret_encrypted), payload.mfa_code):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid MFA code")
    return await _start_session(session, user, response)


@router.get("/auth/me")
async def me(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, object]:
    auth_response = await _auth_response(session, user)
    return {"user": auth_response.user, "organizations": auth_response.organizations}


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    response: Response,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> None:
    auth_session: AuthSession = request.state.auth_session
    auth_session.revoked_at = datetime.now(UTC)
    await session.commit()
    _clear_auth_cookies(response)


@router.post("/auth/verify-email")
async def verify_email(
    payload: EmailTokenRequest,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> AuthTokenResponse:
    token = await _consume_security_token(session, payload.token, "verify")
    user = await session.get(User, token.user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid verification token")
    user.email_verified = True
    await session.commit()
    return await _start_session(session, user, response)


@router.post("/auth/email-verification/request")
async def request_email_verification(
    payload: PasswordResetRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_db_session),
    redis: Redis = Depends(get_redis),
) -> dict[str, str]:
    await _limit_auth(redis, request, "email-verification", payload.email, 5, 3600)
    user = await session.scalar(select(User).where(User.email == payload.email.strip().lower()))
    raw_token = ""
    if user and not user.email_verified:
        raw_token = await _create_security_token(
            session,
            user.id,
            "verify",
            get_settings().email_token_ttl_seconds,
        )
        await session.commit()
        background_tasks.add_task(send_verification_email, user.email, raw_token)
    result = {"message": "If verification is needed, a link will be sent."}
    if raw_token and not get_settings().is_production:
        result["development_token"] = raw_token
    return result


@router.post("/auth/password-reset/request")
async def request_password_reset(
    payload: PasswordResetRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_db_session),
    redis: Redis = Depends(get_redis),
) -> dict[str, str]:
    await _limit_auth(redis, request, "password-reset", payload.email, 5, 3600)
    user = await session.scalar(select(User).where(User.email == payload.email.strip().lower()))
    raw_token = ""
    if user:
        raw_token = await _create_security_token(
            session,
            user.id,
            "reset",
            get_settings().password_reset_ttl_seconds,
        )
        await session.commit()
        background_tasks.add_task(send_password_reset_email, user.email, raw_token)
    result = {"message": "If the account exists, a reset link will be sent."}
    if raw_token and not get_settings().is_production:
        result["development_token"] = raw_token
    return result


@router.post("/auth/password-reset/confirm", status_code=status.HTTP_204_NO_CONTENT)
async def confirm_password_reset(
    payload: PasswordResetConfirmRequest,
    session: AsyncSession = Depends(get_db_session),
) -> None:
    try:
        validate_password(payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    token = await _consume_security_token(session, payload.token, "reset")
    user = await session.get(User, token.user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid reset token")
    user.password_hash = hash_password(payload.password)
    await session.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    await session.commit()


@router.post("/auth/mfa/setup")
async def setup_mfa(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    if user.mfa_enabled:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Disable MFA before enrolling again")
    secret = generate_mfa_secret()
    user.mfa_secret_encrypted = encrypt_mfa_secret(secret)
    user.mfa_enabled = False
    await session.commit()
    return {"secret": secret, "provisioning_uri": provisioning_uri(secret=secret, email=user.email)}


@router.post("/auth/mfa/enable", status_code=status.HTTP_204_NO_CONTENT)
async def enable_mfa(
    payload: MfaCodeRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> None:
    if not user.mfa_secret_encrypted:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="MFA setup is required")
    if not verify_totp(decrypt_mfa_secret(user.mfa_secret_encrypted), payload.code):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid MFA code")
    user.mfa_enabled = True
    await session.commit()


@router.post("/auth/mfa/disable", status_code=status.HTTP_204_NO_CONTENT)
async def disable_mfa(
    payload: MfaCodeRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> None:
    if not user.mfa_enabled or not user.mfa_secret_encrypted:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="MFA is not enabled")
    if not verify_totp(decrypt_mfa_secret(user.mfa_secret_encrypted), payload.code):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid MFA code")
    user.mfa_enabled = False
    user.mfa_secret_encrypted = None
    await session.commit()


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
    response: Response,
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
    return await _start_session(session, user, response)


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


async def _auth_response(
    session: AsyncSession,
    user: User,
    *,
    access_token: str | None = None,
) -> AuthTokenResponse:
    rows = (
        await session.execute(
            select(Organization, OrganizationMember)
            .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
            .where(OrganizationMember.user_id == user.id)
            .order_by(Organization.created_at)
        )
    ).all()
    return AuthTokenResponse(
        access_token=access_token,
        user={"id": user.id, "email": user.email, "name": user.name, "email_verified": user.email_verified},
        organizations=[
            {"id": org.id, "name": org.name, "slug": org.slug, "role": membership.role}
            for org, membership in rows
        ],
    )


async def _start_session(session: AsyncSession, user: User, response: Response) -> AuthTokenResponse:
    raw_token = generate_session_token()
    csrf_token = generate_csrf_token()
    auth_session = AuthSession(
        user_id=user.id,
        token_hash=hash_token(raw_token),
        csrf_hash=hash_token(csrf_token),
        expires_at=session_expiry(),
    )
    session.add(auth_session)
    await session.commit()
    settings = get_settings()
    response.set_cookie(
        settings.auth_cookie_name,
        raw_token,
        max_age=settings.auth_token_ttl_seconds,
        httponly=True,
        secure=settings.is_production,
        samesite="strict",
        path="/",
    )
    response.set_cookie(
        settings.csrf_cookie_name,
        csrf_token,
        max_age=settings.auth_token_ttl_seconds,
        httponly=False,
        secure=settings.is_production,
        samesite="strict",
        path="/",
    )
    return await _auth_response(
        session,
        user,
        access_token=None if settings.is_production else raw_token,
    )


def _clear_auth_cookies(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(settings.auth_cookie_name, path="/")
    response.delete_cookie(settings.csrf_cookie_name, path="/")


async def _create_security_token(
    session: AsyncSession,
    user_id: str,
    purpose: str,
    ttl_seconds: int,
) -> str:
    await session.execute(
        update(SecurityToken)
        .where(
            SecurityToken.user_id == user_id,
            SecurityToken.purpose == purpose,
            SecurityToken.used_at.is_(None),
        )
        .values(used_at=datetime.now(UTC))
    )
    raw_token = generate_security_token(purpose)
    session.add(
        SecurityToken(
            user_id=user_id,
            purpose=purpose,
            token_hash=hash_token(raw_token),
            expires_at=datetime.now(UTC) + timedelta(seconds=ttl_seconds),
        )
    )
    return raw_token


async def _consume_security_token(
    session: AsyncSession,
    raw_token: str,
    purpose: str,
) -> SecurityToken:
    token = await session.scalar(
        select(SecurityToken).where(
            SecurityToken.token_hash == hash_token(raw_token),
            SecurityToken.purpose == purpose,
            SecurityToken.used_at.is_(None),
            SecurityToken.expires_at > datetime.now(UTC),
        )
    )
    if not token:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired token")
    token.used_at = datetime.now(UTC)
    return token


async def _limit_auth(
    redis: Redis,
    request: Request,
    scope: str,
    email: str,
    limit: int,
    window_seconds: int,
) -> None:
    identity = f"{client_ip(request)}:{email.strip().lower()}"
    await enforce_rate_limit(
        redis,
        scope=scope,
        identity=identity,
        limit=limit,
        window_seconds=window_seconds,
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

import json
import secrets
from datetime import UTC, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ApiKey, AuditLog, GuardrailPolicy, Organization, ProviderCredential, User
from app.db.session import get_db_session, hash_api_key
from app.saas_auth import get_current_user, require_org_membership
from app.saas_schemas import (
    ApiKeyCreateRequest,
    ApiKeyCreateResponse,
    ApiKeyResponse,
    ApiKeyUpdateRequest,
    GuardrailPolicyResponse,
    GuardrailPolicyUpsertRequest,
    ProviderCredentialResponse,
    ProviderCredentialTestResponse,
    ProviderCredentialUpsertRequest,
)
from app.services.billing import ensure_can_create_api_key, ensure_can_create_provider_credential
from app.services.credential_vault import (
    encrypt_provider_secret,
    key_hint,
    rotate_provider_encryption,
    test_provider_credential,
)
from app.services.guardrails import parse_blocked_keywords, serialize_blocked_keywords
from app.services.url_security import validate_outbound_url

router = APIRouter()


@router.get("/orgs/{organization_id}/api-keys")
async def list_api_keys(
    organization_id: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, list[ApiKeyResponse]]:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin", "developer", "viewer"),
    )
    keys = (
        await session.scalars(
            select(ApiKey)
            .where(ApiKey.organization_id == organization_id)
            .order_by(ApiKey.created_at.desc(), ApiKey.name)
        )
    ).all()
    return {"data": [_api_key_response(key) for key in keys]}


@router.post(
    "/orgs/{organization_id}/api-keys",
    response_model=ApiKeyCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_api_key(
    organization_id: str,
    payload: ApiKeyCreateRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiKeyCreateResponse:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin", "developer"),
    )
    organization = await _get_organization(session, organization_id)
    await ensure_can_create_api_key(session, organization)
    raw_key = _generate_gateway_key()
    api_key = ApiKey(
        organization_id=organization_id,
        key_hash=hash_api_key(raw_key),
        name=payload.name.strip(),
        team=payload.team.strip(),
        prefix=raw_key[:18],
        requests_per_minute=payload.requests_per_minute,
        requests_per_day=payload.requests_per_day,
        tokens_per_day=payload.tokens_per_day,
        daily_cost_limit_usd=Decimal(str(payload.daily_cost_limit_usd)),
        monthly_cost_limit_usd=(
            Decimal(str(payload.monthly_cost_limit_usd))
            if payload.monthly_cost_limit_usd is not None
            else None
        ),
        model_allowlist=_serialize_allowlist(payload.model_allowlist),
        provider_allowlist=_serialize_allowlist(payload.provider_allowlist),
        created_by_user_id=user.id,
    )
    session.add(api_key)
    await session.flush()
    session.add(
        AuditLog(
            organization_id=organization_id,
            user_id=user.id,
            action="api_key.created",
            resource_type="api_key",
            resource_id=api_key.id,
            metadata_json=json.dumps(
                {
                    "model_allowlist": payload.model_allowlist,
                    "provider_allowlist": payload.provider_allowlist,
                },
                separators=(",", ":"),
            ),
        )
    )
    await session.commit()
    return ApiKeyCreateResponse(api_key=_api_key_response(api_key), secret_key=raw_key)


@router.put("/orgs/{organization_id}/api-keys/{api_key_id}")
async def update_api_key(
    organization_id: str,
    api_key_id: str,
    payload: ApiKeyUpdateRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, ApiKeyResponse]:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin", "developer"),
    )
    api_key = await session.scalar(
        select(ApiKey).where(ApiKey.organization_id == organization_id, ApiKey.id == api_key_id)
    )
    if not api_key:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found")

    api_key.name = payload.name.strip()
    api_key.team = payload.team.strip()
    api_key.requests_per_minute = payload.requests_per_minute
    api_key.requests_per_day = payload.requests_per_day
    api_key.tokens_per_day = payload.tokens_per_day
    api_key.daily_cost_limit_usd = Decimal(str(payload.daily_cost_limit_usd))
    api_key.monthly_cost_limit_usd = (
        Decimal(str(payload.monthly_cost_limit_usd))
        if payload.monthly_cost_limit_usd is not None
        else None
    )
    api_key.model_allowlist = _serialize_allowlist(payload.model_allowlist)
    api_key.provider_allowlist = _serialize_allowlist(payload.provider_allowlist)
    api_key.enabled = payload.enabled and api_key.revoked_at is None
    session.add(
        AuditLog(
            organization_id=organization_id,
            user_id=user.id,
            action="api_key.updated",
            resource_type="api_key",
            resource_id=api_key.id,
            metadata_json=json.dumps(
                {
                    "model_allowlist": payload.model_allowlist,
                    "provider_allowlist": payload.provider_allowlist,
                    "enabled": api_key.enabled,
                },
                separators=(",", ":"),
            ),
        )
    )
    await session.commit()
    return {"data": _api_key_response(api_key)}


@router.post("/orgs/{organization_id}/api-keys/{api_key_id}/revoke")
async def revoke_api_key(
    organization_id: str,
    api_key_id: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, ApiKeyResponse]:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin", "developer"),
    )
    api_key = await session.scalar(
        select(ApiKey).where(ApiKey.organization_id == organization_id, ApiKey.id == api_key_id)
    )
    if not api_key:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found")

    api_key.enabled = False
    api_key.revoked_at = datetime.now(UTC)
    session.add(
        AuditLog(
            organization_id=organization_id,
            user_id=user.id,
            action="api_key.revoked",
            resource_type="api_key",
            resource_id=api_key.id,
        )
    )
    await session.commit()
    return {"data": _api_key_response(api_key)}


@router.get("/orgs/{organization_id}/provider-credentials")
async def list_provider_credentials(
    organization_id: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, list[ProviderCredentialResponse]]:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin", "developer", "viewer"),
    )
    credentials = (
        await session.scalars(
            select(ProviderCredential)
            .where(ProviderCredential.organization_id == organization_id)
            .order_by(ProviderCredential.provider)
        )
    ).all()
    return {"data": [_provider_credential_response(credential) for credential in credentials]}


@router.put("/orgs/{organization_id}/provider-credentials/{provider}")
async def upsert_provider_credential(
    organization_id: str,
    provider: str,
    payload: ProviderCredentialUpsertRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, ProviderCredentialResponse]:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin", "developer"),
    )
    if payload.provider != provider:
        raise HTTPException(status_code=422, detail="Provider path/body mismatch")

    organization = await _get_organization(session, organization_id)
    await ensure_can_create_provider_credential(session, organization, provider)
    credential = await session.scalar(
        select(ProviderCredential).where(
            ProviderCredential.organization_id == organization_id,
            ProviderCredential.provider == provider,
        )
    )
    base_url = payload.base_url
    if base_url:
        try:
            base_url = await validate_outbound_url(base_url, label="Provider base URL")
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    encrypted_api_key = encrypt_provider_secret(payload.api_key)
    now = datetime.now(UTC)
    if credential:
        credential.encrypted_api_key = encrypted_api_key
        credential.base_url = base_url
        credential.enabled = payload.enabled
        credential.updated_at = now
    else:
        credential = ProviderCredential(
            organization_id=organization_id,
            provider=provider,
            encrypted_api_key=encrypted_api_key,
            base_url=base_url,
            enabled=payload.enabled,
            updated_at=now,
        )
        session.add(credential)
        await session.flush()

    session.add(
        AuditLog(
            organization_id=organization_id,
            user_id=user.id,
            action="provider_credential.upserted",
            resource_type="provider_credential",
            resource_id=credential.id,
            metadata_json=json.dumps({"provider": provider}, separators=(",", ":")),
        )
    )
    await session.commit()
    return {"data": _provider_credential_response(credential)}


@router.post("/orgs/{organization_id}/provider-credentials/{provider}/rotate")
async def rotate_provider_credential(
    organization_id: str,
    provider: str,
    payload: ProviderCredentialUpsertRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, ProviderCredentialResponse]:
    response = await upsert_provider_credential(
        organization_id=organization_id,
        provider=provider,
        payload=payload,
        user=user,
        session=session,
    )
    session.add(
        AuditLog(
            organization_id=organization_id,
            user_id=user.id,
            action="provider_credential.rotated",
            resource_type="provider_credential",
            resource_id=response["data"].id,
            metadata_json=json.dumps({"provider": provider}, separators=(",", ":")),
        )
    )
    await session.commit()
    return response


@router.post("/orgs/{organization_id}/provider-credentials/rotate-encryption")
async def rotate_provider_encryption_key(
    organization_id: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, int]:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin"),
    )
    count = await rotate_provider_encryption(session, organization_id=organization_id)
    session.add(
        AuditLog(
            organization_id=organization_id,
            user_id=user.id,
            action="provider_encryption.rotated",
            resource_type="organization",
            resource_id=organization_id,
            metadata_json=json.dumps({"credential_count": count}, separators=(",", ":")),
        )
    )
    await session.commit()
    return {"rotated": count}


@router.post(
    "/orgs/{organization_id}/provider-credentials/{provider}/test",
    response_model=ProviderCredentialTestResponse,
)
async def test_saved_provider_credential(
    organization_id: str,
    provider: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ProviderCredentialTestResponse:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin", "developer"),
    )
    credential = await session.scalar(
        select(ProviderCredential).where(
            ProviderCredential.organization_id == organization_id,
            ProviderCredential.provider == provider,
        )
    )
    if not credential:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Provider credential not found")

    result = await test_provider_credential(
        provider=provider,
        encrypted_api_key=credential.encrypted_api_key,
        base_url=credential.base_url,
    )
    session.add(
        AuditLog(
            organization_id=organization_id,
            user_id=user.id,
            action="provider_credential.tested",
            resource_type="provider_credential",
            resource_id=credential.id,
            metadata_json=json.dumps(result, separators=(",", ":")),
        )
    )
    await session.commit()
    return ProviderCredentialTestResponse(**result)


@router.get("/orgs/{organization_id}/guardrail-policies")
async def list_guardrail_policies(
    organization_id: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, list[GuardrailPolicyResponse]]:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin", "developer", "viewer"),
    )
    policies = (
        await session.scalars(
            select(GuardrailPolicy)
            .where(GuardrailPolicy.organization_id == organization_id)
            .order_by(GuardrailPolicy.created_at.desc(), GuardrailPolicy.name)
        )
    ).all()
    return {"data": [_guardrail_policy_response(policy) for policy in policies]}


@router.post(
    "/orgs/{organization_id}/guardrail-policies",
    status_code=status.HTTP_201_CREATED,
)
async def create_guardrail_policy(
    organization_id: str,
    payload: GuardrailPolicyUpsertRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, GuardrailPolicyResponse]:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin", "developer"),
    )
    policy = GuardrailPolicy(
        organization_id=organization_id,
        name=payload.name.strip(),
        enabled=payload.enabled,
        block_pii=payload.block_pii,
        block_secrets=payload.block_secrets,
        blocked_keywords=serialize_blocked_keywords(payload.blocked_keywords),
        max_prompt_chars=payload.max_prompt_chars,
    )
    session.add(policy)
    await session.flush()
    session.add(
        AuditLog(
            organization_id=organization_id,
            user_id=user.id,
            action="guardrail_policy.created",
            resource_type="guardrail_policy",
            resource_id=policy.id,
            metadata_json=json.dumps(_guardrail_policy_metadata(policy), separators=(",", ":")),
        )
    )
    await session.commit()
    return {"data": _guardrail_policy_response(policy)}


@router.put("/orgs/{organization_id}/guardrail-policies/{policy_id}")
async def update_guardrail_policy(
    organization_id: str,
    policy_id: str,
    payload: GuardrailPolicyUpsertRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, GuardrailPolicyResponse]:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin", "developer"),
    )
    policy = await session.scalar(
        select(GuardrailPolicy).where(
            GuardrailPolicy.organization_id == organization_id,
            GuardrailPolicy.id == policy_id,
        )
    )
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Guardrail policy not found")

    policy.name = payload.name.strip()
    policy.enabled = payload.enabled
    policy.block_pii = payload.block_pii
    policy.block_secrets = payload.block_secrets
    policy.blocked_keywords = serialize_blocked_keywords(payload.blocked_keywords)
    policy.max_prompt_chars = payload.max_prompt_chars
    session.add(
        AuditLog(
            organization_id=organization_id,
            user_id=user.id,
            action="guardrail_policy.updated",
            resource_type="guardrail_policy",
            resource_id=policy.id,
            metadata_json=json.dumps(_guardrail_policy_metadata(policy), separators=(",", ":")),
        )
    )
    await session.commit()
    return {"data": _guardrail_policy_response(policy)}


def _api_key_response(api_key: ApiKey) -> ApiKeyResponse:
    return ApiKeyResponse(
        id=api_key.id,
        name=api_key.name,
        team=api_key.team,
        prefix=api_key.prefix,
        enabled=api_key.enabled,
        requests_per_minute=api_key.requests_per_minute,
        requests_per_day=api_key.requests_per_day,
        tokens_per_day=api_key.tokens_per_day,
        daily_cost_limit_usd=str(api_key.daily_cost_limit_usd),
        monthly_cost_limit_usd=str(api_key.monthly_cost_limit_usd) if api_key.monthly_cost_limit_usd is not None else None,
        model_allowlist=_parse_allowlist(api_key.model_allowlist),
        provider_allowlist=_parse_allowlist(api_key.provider_allowlist),
        created_at=api_key.created_at.isoformat(),
        revoked_at=api_key.revoked_at.isoformat() if api_key.revoked_at else None,
    )


async def _get_organization(session: AsyncSession, organization_id: str) -> Organization:
    organization = await session.scalar(select(Organization).where(Organization.id == organization_id))
    if not organization:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")
    return organization


def _provider_credential_response(credential: ProviderCredential) -> ProviderCredentialResponse:
    return ProviderCredentialResponse(
        id=credential.id,
        provider=credential.provider,
        base_url=credential.base_url,
        enabled=credential.enabled,
        configured=bool(credential.encrypted_api_key),
        key_hint=key_hint(credential.encrypted_api_key),
        updated_at=credential.updated_at.isoformat(),
    )


def _guardrail_policy_response(policy: GuardrailPolicy) -> GuardrailPolicyResponse:
    return GuardrailPolicyResponse(
        id=policy.id,
        name=policy.name,
        enabled=policy.enabled,
        block_pii=policy.block_pii,
        block_secrets=policy.block_secrets,
        blocked_keywords=parse_blocked_keywords(policy.blocked_keywords),
        max_prompt_chars=policy.max_prompt_chars,
        created_at=policy.created_at.isoformat(),
    )


def _guardrail_policy_metadata(policy: GuardrailPolicy) -> dict[str, object]:
    return {
        "enabled": policy.enabled,
        "block_pii": policy.block_pii,
        "block_secrets": policy.block_secrets,
        "blocked_keywords": parse_blocked_keywords(policy.blocked_keywords),
        "max_prompt_chars": policy.max_prompt_chars,
    }


def _generate_gateway_key() -> str:
    return f"gw_live_{secrets.token_urlsafe(32)}"


def _serialize_allowlist(values: list[str]) -> str:
    normalized = []
    seen = set()
    for value in values:
        clean = value.strip()
        key = clean.lower()
        if clean and key not in seen:
            normalized.append(clean)
            seen.add(key)
    return json.dumps(normalized, separators=(",", ":"))


def _parse_allowlist(value: str | None) -> list[str]:
    if not value:
        return []
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return [item.strip() for item in value.split(",") if item.strip()]
    if not isinstance(parsed, list):
        return []
    return [str(item).strip() for item in parsed if str(item).strip()]

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ApiKey, LlmRequest, ProviderAttempt, User
from app.db.session import get_db_session
from app.saas_auth import get_current_user, require_org_membership
from app.saas_schemas import ProviderAttemptResponse, RequestLogDetailResponse, RequestLogResponse
from app.services.usage import money

router = APIRouter()


@router.get("/orgs/{organization_id}/request-logs")
async def list_request_logs(
    organization_id: str,
    status_filter: str | None = Query(default=None, alias="status"),
    model: str | None = None,
    provider: str | None = None,
    api_key_id: str | None = None,
    q: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, list[RequestLogResponse]]:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin", "developer", "viewer"),
    )
    conditions = [LlmRequest.organization_id == organization_id]
    if status_filter:
        conditions.append(LlmRequest.status == status_filter)
    if model:
        conditions.append(LlmRequest.model_alias == model)
    if provider:
        conditions.append(LlmRequest.provider == provider)
    if api_key_id:
        conditions.append(LlmRequest.api_key_id == api_key_id)
    if q:
        like = f"%{q.strip()}%"
        conditions.append(
            or_(
                LlmRequest.request_id.ilike(like),
                LlmRequest.model_alias.ilike(like),
                LlmRequest.provider.ilike(like),
                LlmRequest.provider_model.ilike(like),
                LlmRequest.error_message.ilike(like),
                ApiKey.name.ilike(like),
                ApiKey.team.ilike(like),
            )
        )

    rows = (
        await session.execute(
            select(LlmRequest, ApiKey)
            .join(
                ApiKey,
                and_(
                    ApiKey.id == LlmRequest.api_key_id,
                    ApiKey.organization_id == organization_id,
                ),
            )
            .where(and_(*conditions))
            .order_by(LlmRequest.created_at.desc())
            .limit(limit)
        )
    ).all()
    return {"data": [_request_log_response(log, api_key) for log, api_key in rows]}


@router.get("/orgs/{organization_id}/request-logs/{log_id}", response_model=RequestLogDetailResponse)
async def get_request_log_detail(
    organization_id: str,
    log_id: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> RequestLogDetailResponse:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin", "developer", "viewer"),
    )
    row = (
        await session.execute(
            select(LlmRequest, ApiKey)
            .join(
                ApiKey,
                and_(
                    ApiKey.id == LlmRequest.api_key_id,
                    ApiKey.organization_id == organization_id,
                ),
            )
            .where(LlmRequest.organization_id == organization_id, LlmRequest.id == log_id)
        )
    ).first()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Request log not found")

    log, api_key = row
    attempts = (
        await session.scalars(
            select(ProviderAttempt)
            .where(
                ProviderAttempt.organization_id == organization_id,
                ProviderAttempt.api_key_id == log.api_key_id,
                ProviderAttempt.model_alias == log.model_alias,
                ProviderAttempt.created_at >= log.created_at,
            )
            .order_by(ProviderAttempt.created_at.asc())
            .limit(10)
        )
    ).all()
    return RequestLogDetailResponse(
        log=_request_log_response(log, api_key),
        attempts=[_provider_attempt_response(attempt) for attempt in attempts],
        redacted_request=log.redacted_request,
        redacted_response=log.redacted_response,
    )


def _request_log_response(log: LlmRequest, api_key: ApiKey) -> RequestLogResponse:
    return RequestLogResponse(
        id=log.id,
        request_id=log.request_id,
        api_key_id=log.api_key_id,
        api_key_name=api_key.name,
        api_key_prefix=api_key.prefix,
        team=api_key.team,
        model_alias=log.model_alias,
        provider=log.provider,
        provider_model=log.provider_model,
        input_tokens=log.input_tokens,
        output_tokens=log.output_tokens,
        estimated_cost_usd=money(log.estimated_cost_usd),
        billable_cost_usd=money(log.billable_cost_usd),
        latency_ms=log.latency_ms,
        cache_hit=log.cache_hit,
        fallback_used=log.fallback_used,
        status=log.status,
        error_message=log.error_message,
        created_at=log.created_at.isoformat(),
    )


def _provider_attempt_response(attempt: ProviderAttempt) -> ProviderAttemptResponse:
    return ProviderAttemptResponse(
        id=attempt.id,
        provider=attempt.provider,
        provider_model=attempt.provider_model,
        status=attempt.status,
        latency_ms=attempt.latency_ms,
        error_message=attempt.error_message,
        created_at=attempt.created_at.isoformat(),
    )

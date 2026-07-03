from decimal import Decimal

from app.db.models import LlmRequest, ProviderAttempt
from app.db.session import AsyncSessionLocal


async def log_llm_request(
    *,
    organization_id: str,
    api_key_id: str,
    request_id: str | None = None,
    model_alias: str,
    provider: str,
    provider_model: str,
    input_tokens: int,
    output_tokens: int,
    estimated_cost_usd: Decimal,
    latency_ms: int,
    cache_hit: bool,
    fallback_used: bool,
    status: str,
    error_message: str | None = None,
    redacted_request: str | None = None,
    redacted_response: str | None = None,
) -> None:
    async with AsyncSessionLocal() as session:
        session.add(
            LlmRequest(
                organization_id=organization_id,
                api_key_id=api_key_id,
                request_id=request_id,
                model_alias=model_alias,
                provider=provider,
                provider_model=provider_model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                estimated_cost_usd=estimated_cost_usd,
                billable_cost_usd=estimated_cost_usd,
                latency_ms=latency_ms,
                cache_hit=cache_hit,
                fallback_used=fallback_used,
                status=status,
                error_message=error_message,
                redacted_request=redacted_request,
                redacted_response=redacted_response,
            )
        )
        await session.commit()


async def log_provider_attempt(
    *,
    organization_id: str,
    api_key_id: str,
    model_alias: str,
    provider: str,
    provider_model: str,
    status: str,
    latency_ms: int,
    error_message: str | None = None,
) -> None:
    async with AsyncSessionLocal() as session:
        session.add(
            ProviderAttempt(
                organization_id=organization_id,
                api_key_id=api_key_id,
                model_alias=model_alias,
                provider=provider,
                provider_model=provider_model,
                status=status,
                latency_ms=latency_ms,
                error_message=error_message,
            )
        )
        await session.commit()

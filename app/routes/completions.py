from decimal import Decimal
from time import perf_counter

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_api_key
from app.config import get_settings
from app.db.models import ApiKey
from app.db.session import get_db_session
from app.rate_limit_dependency import enforce_rate_limit
from app.redis_client import get_redis
from app.routes.models import get_model_router
from app.schemas import ChatCompletionRequest, ChatCompletionResponse
from app.services.cache import build_cache_key, get_cached_response, set_cached_response
from app.services.cost_tracker import calculate_cost, get_provider_rate
from app.services.fallback import AllProvidersFailed, call_with_fallback
from app.services.logger import log_llm_request, log_provider_attempt
from app.services.router import ModelRouter

router = APIRouter()


@router.post("/v1/chat/completions", response_model=ChatCompletionResponse)
async def chat_completions(
    payload: ChatCompletionRequest,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    api_key: ApiKey = Depends(get_current_api_key),
    session: AsyncSession = Depends(get_db_session),
    redis: Redis = Depends(get_redis),
    model_router: ModelRouter = Depends(get_model_router),
) -> ChatCompletionResponse:
    await enforce_rate_limit(response=response, api_key=api_key, session=session, redis=redis)

    if payload.stream:
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail="Streaming is planned after the MVP",
        )

    try:
        route_targets = model_router.resolve_chain(payload.model)
    except KeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown model alias: {payload.model}",
        ) from exc

    primary_target = route_targets[0]

    started = perf_counter()
    organization_id = api_key.organization_id
    request_id = getattr(request.state, "request_id", None)
    cache_key = f"org:{organization_id}:{build_cache_key(payload)}"
    cache_mode = request.headers.get("X-Cache-Mode", "").lower()

    if cache_mode != "bypass":
        cached_response = await get_cached_response(redis=redis, cache_key=cache_key)
        if cached_response is not None:
            latency_ms = int((perf_counter() - started) * 1000)
            background_tasks.add_task(
                log_llm_request,
                organization_id=organization_id,
                api_key_id=api_key.id,
                request_id=request_id,
                model_alias=payload.model,
                provider=primary_target.provider_name,
                provider_model=primary_target.provider_model,
                input_tokens=cached_response.usage.prompt_tokens,
                output_tokens=cached_response.usage.completion_tokens,
                estimated_cost_usd=Decimal("0"),
                latency_ms=latency_ms,
                cache_hit=True,
                fallback_used=False,
                status="success",
            )
            response.headers["X-Cache"] = "HIT"
            response.headers["X-Fallback-Used"] = "false"
            return cached_response

    options = payload.model_dump(exclude={"model", "messages", "stream"}, exclude_none=True)
    messages = [message.model_dump() for message in payload.messages]

    try:
        fallback_result = await call_with_fallback(
            targets=route_targets,
            messages=messages,
            options=options,
        )
    except AllProvidersFailed as exc:
        latency_ms = int((perf_counter() - started) * 1000)
        for attempt in exc.attempts:
            await log_provider_attempt(
                organization_id=organization_id,
                api_key_id=api_key.id,
                model_alias=payload.model,
                provider=attempt.target.provider_name,
                provider_model=attempt.target.provider_model,
                status=attempt.status,
                latency_ms=attempt.latency_ms,
                error_message=attempt.error_message,
            )

        await log_llm_request(
            organization_id=organization_id,
            api_key_id=api_key.id,
            request_id=request_id,
            model_alias=payload.model,
            provider=primary_target.provider_name,
            provider_model=primary_target.provider_model,
            input_tokens=0,
            output_tokens=0,
            estimated_cost_usd=calculate_cost(
                input_tokens=0,
                output_tokens=0,
                input_rate_per_1m=primary_target.input_rate_per_1m,
                output_rate_per_1m=primary_target.output_rate_per_1m,
            ),
            latency_ms=latency_ms,
            cache_hit=False,
            fallback_used=len(exc.attempts) > 1,
            status="error",
            error_message="; ".join(
                attempt.error_message or "Provider request failed" for attempt in exc.attempts
            ),
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="All providers failed",
        ) from exc

    latency_ms = int((perf_counter() - started) * 1000)
    provider_response = fallback_result.response
    successful_target = fallback_result.target
    provider_rate = await get_provider_rate(
        session,
        provider=successful_target.provider_name,
        model=successful_target.provider_model,
    )
    input_rate_per_1m = provider_rate.input_rate_per_1m if provider_rate else successful_target.input_rate_per_1m
    output_rate_per_1m = provider_rate.output_rate_per_1m if provider_rate else successful_target.output_rate_per_1m
    estimated_cost = calculate_cost(
        input_tokens=provider_response.usage.prompt_tokens,
        output_tokens=provider_response.usage.completion_tokens,
        input_rate_per_1m=input_rate_per_1m,
        output_rate_per_1m=output_rate_per_1m,
    )

    for attempt in fallback_result.attempts:
        background_tasks.add_task(
            log_provider_attempt,
            organization_id=organization_id,
            api_key_id=api_key.id,
            model_alias=payload.model,
            provider=attempt.target.provider_name,
            provider_model=attempt.target.provider_model,
            status=attempt.status,
            latency_ms=attempt.latency_ms,
            error_message=attempt.error_message,
        )

    background_tasks.add_task(
        log_llm_request,
        organization_id=organization_id,
        api_key_id=api_key.id,
        request_id=request_id,
        model_alias=payload.model,
        provider=successful_target.provider_name,
        provider_model=successful_target.provider_model,
        input_tokens=provider_response.usage.prompt_tokens,
        output_tokens=provider_response.usage.completion_tokens,
        estimated_cost_usd=estimated_cost,
        latency_ms=latency_ms,
        cache_hit=False,
        fallback_used=fallback_result.fallback_used,
        status="success",
    )
    background_tasks.add_task(
        set_cached_response,
        redis=redis,
        cache_key=cache_key,
        response=provider_response,
        ttl_seconds=get_settings().cache_ttl_seconds,
    )
    response.headers["X-Cache"] = "MISS"
    response.headers["X-Fallback-Used"] = str(fallback_result.fallback_used).lower()
    return provider_response

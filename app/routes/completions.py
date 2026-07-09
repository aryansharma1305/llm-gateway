import json
from decimal import Decimal
from time import perf_counter

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from redis.asyncio import Redis

from app.auth import get_current_api_key
from app.config import get_settings
from app.db.models import ApiKey
from app.db.session import get_db_session
from app.rate_limit_dependency import enforce_rate_limit
from app.redis_client import get_redis
from app.routes.models import get_model_router
from app.schemas import ChatCompletionRequest, ChatCompletionResponse
from app.services.cache import build_cache_key, get_cached_response, set_cached_response
from app.services.advanced_routing import resolve_org_route_chain
from app.services.cost_tracker import calculate_cost, get_provider_rate
from app.services.credential_vault import load_runtime_provider_credentials
from app.services.fallback import AllProvidersFailed, call_stream_with_fallback, call_with_fallback
from app.services.guardrails import evaluate_guardrails, redact_messages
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

    started = perf_counter()
    organization_id = api_key.organization_id
    request_id = getattr(request.state, "request_id", None)
    options = payload.model_dump(exclude={"model", "messages", "stream"}, exclude_none=True)
    messages = [message.model_dump() for message in payload.messages]
    route_targets = await resolve_org_route_chain(
        session,
        organization_id=organization_id,
        alias=payload.model,
        model_router=model_router,
    )
    if route_targets is None:
        try:
            route_targets = model_router.resolve_chain(payload.model)
        except KeyError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unknown model alias: {payload.model}",
            ) from exc

    primary_target = route_targets[0]
    allowlist_error = _api_key_allowlist_error(api_key=api_key, model_alias=payload.model, route_targets=route_targets)
    if allowlist_error:
        latency_ms = int((perf_counter() - started) * 1000)
        await log_llm_request(
            organization_id=organization_id,
            api_key_id=api_key.id,
            request_id=request_id,
            model_alias=payload.model,
            provider=primary_target.provider_name,
            provider_model=primary_target.provider_model,
            input_tokens=_count_prompt_tokens(messages),
            output_tokens=0,
            estimated_cost_usd=Decimal("0"),
            latency_ms=latency_ms,
            cache_hit=False,
            fallback_used=False,
            status="blocked",
            error_message=allowlist_error,
            redacted_request=redact_messages(messages),
        )
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=allowlist_error)

    route_targets = _filter_targets_by_provider_allowlist(api_key, route_targets)
    primary_target = route_targets[0]
    provider_credentials = await load_runtime_provider_credentials(
        session,
        organization_id=organization_id,
    )
    cache_key = f"org:{organization_id}:key:{api_key.id}:{build_cache_key(payload)}"
    cache_mode = request.headers.get("X-Cache-Mode", "").lower()

    guardrail_decision = await evaluate_guardrails(
        session=session,
        organization_id=organization_id,
        messages=messages,
    )
    if not guardrail_decision.allowed:
        latency_ms = int((perf_counter() - started) * 1000)
        error_message = guardrail_decision.reason or "Guardrail blocked request."
        await log_llm_request(
            organization_id=organization_id,
            api_key_id=api_key.id,
            request_id=request_id,
            model_alias=payload.model,
            provider=primary_target.provider_name,
            provider_model=primary_target.provider_model,
            input_tokens=_count_prompt_tokens(messages),
            output_tokens=0,
            estimated_cost_usd=Decimal("0"),
            latency_ms=latency_ms,
            cache_hit=False,
            fallback_used=False,
            status="blocked",
            error_message=error_message,
            redacted_request=redact_messages(messages),
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "message": "Guardrail blocked request",
                "reason": error_message,
                "policy_id": guardrail_decision.policy_id,
                "policy_name": guardrail_decision.policy_name,
                "matched_rule": guardrail_decision.matched_rule,
            },
        )

    if not payload.stream and cache_mode != "bypass":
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

    if payload.stream:
        return await _stream_chat_completions(
            payload=payload,
            route_targets=route_targets,
            organization_id=organization_id,
            api_key=api_key,
            request_id=request_id,
            started=started,
            session=session,
            provider_credentials=provider_credentials,
        )

    try:
        fallback_result = await call_with_fallback(
            targets=route_targets,
            messages=messages,
            options=options,
            provider_credentials=provider_credentials,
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


async def _stream_chat_completions(
    *,
    payload: ChatCompletionRequest,
    route_targets,
    organization_id: str,
    api_key: ApiKey,
    request_id: str | None,
    started: float,
    session: AsyncSession,
    provider_credentials: dict | None = None,
) -> StreamingResponse:
    options = payload.model_dump(exclude={"model", "messages", "stream"}, exclude_none=True)
    messages = [message.model_dump() for message in payload.messages]
    primary_target = route_targets[0]

    try:
        streaming_result = await call_stream_with_fallback(
            targets=route_targets,
            messages=messages,
            options=options,
            provider_credentials=provider_credentials,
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
            input_tokens=_count_prompt_tokens(messages),
            output_tokens=0,
            estimated_cost_usd=Decimal("0"),
            latency_ms=latency_ms,
            cache_hit=False,
            fallback_used=len(exc.attempts) > 1,
            status="error",
            error_message="; ".join(
                attempt.error_message or "Provider stream failed" for attempt in exc.attempts
            ),
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="All providers failed",
        ) from exc

    async def event_stream():
        streamed_text: list[str] = []
        latency_ms = 0
        status_value = "success"
        error_message: str | None = None
        try:
            for attempt in streaming_result.attempts:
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

            yield _sse_data(streaming_result.first_chunk.model_dump_json())
            _append_chunk_text(streamed_text, streaming_result.first_chunk)
            async for chunk in streaming_result.stream:
                _append_chunk_text(streamed_text, chunk)
                yield _sse_data(chunk.model_dump_json())
            yield "data: [DONE]\n\n"
        except Exception as exc:
            status_value = "error"
            error_message = str(exc)
            yield _sse_data(json.dumps({"error": {"message": "Provider stream failed"}}))
            yield "data: [DONE]\n\n"
        finally:
            latency_ms = int((perf_counter() - started) * 1000)
            provider_rate = await get_provider_rate(
                session,
                provider=streaming_result.target.provider_name,
                model=streaming_result.target.provider_model,
            )
            input_rate_per_1m = provider_rate.input_rate_per_1m if provider_rate else streaming_result.target.input_rate_per_1m
            output_rate_per_1m = provider_rate.output_rate_per_1m if provider_rate else streaming_result.target.output_rate_per_1m
            input_tokens = _count_prompt_tokens(messages)
            output_tokens = len("".join(streamed_text).split())
            estimated_cost = calculate_cost(
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                input_rate_per_1m=input_rate_per_1m,
                output_rate_per_1m=output_rate_per_1m,
            )
            await log_llm_request(
                organization_id=organization_id,
                api_key_id=api_key.id,
                request_id=request_id,
                model_alias=payload.model,
                provider=streaming_result.target.provider_name,
                provider_model=streaming_result.target.provider_model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                estimated_cost_usd=estimated_cost,
                latency_ms=latency_ms,
                cache_hit=False,
                fallback_used=streaming_result.fallback_used,
                status=status_value,
                error_message=error_message,
            )

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Cache": "BYPASS",
            "X-Fallback-Used": str(streaming_result.fallback_used).lower(),
        },
    )


def _sse_data(payload: str) -> str:
    return f"data: {payload}\n\n"


def _append_chunk_text(streamed_text: list[str], chunk) -> None:
    for choice in chunk.choices:
        if choice.delta.content:
            streamed_text.append(choice.delta.content)


def _count_prompt_tokens(messages: list[dict[str, str]]) -> int:
    return sum(len(message.get("content", "").split()) for message in messages)


def _api_key_allowlist_error(*, api_key: ApiKey, model_alias: str, route_targets) -> str | None:
    model_allowlist = _parse_allowlist(api_key.model_allowlist)
    if model_allowlist:
        allowed_models = {item.lower() for item in model_allowlist}
        target_models = {target.provider_model.lower() for target in route_targets}
        if model_alias.lower() not in allowed_models and not target_models.intersection(allowed_models):
            return "API key is not allowed to use this model."

    provider_allowlist = _parse_allowlist(api_key.provider_allowlist)
    if provider_allowlist:
        allowed_providers = {item.lower() for item in provider_allowlist}
        if not any(target.provider_name.lower() in allowed_providers for target in route_targets):
            return "API key is not allowed to use any provider for this model."

    return None


def _filter_targets_by_provider_allowlist(api_key: ApiKey, route_targets):
    provider_allowlist = _parse_allowlist(api_key.provider_allowlist)
    if not provider_allowlist:
        return route_targets
    allowed_providers = {item.lower() for item in provider_allowlist}
    return [target for target in route_targets if target.provider_name.lower() in allowed_providers]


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

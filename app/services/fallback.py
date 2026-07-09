from dataclasses import dataclass
from time import perf_counter
from collections.abc import AsyncIterator
from typing import Any

from app.providers import ProviderError
from app.schemas import ChatCompletionResponse, ChatCompletionStreamChunk
from app.services.router import RouteTarget


@dataclass(frozen=True)
class ProviderAttemptResult:
    target: RouteTarget
    status: str
    latency_ms: int
    error_message: str | None = None


@dataclass(frozen=True)
class FallbackResult:
    response: ChatCompletionResponse
    target: RouteTarget
    attempts: list[ProviderAttemptResult]

    @property
    def fallback_used(self) -> bool:
        return len(self.attempts) > 1


@dataclass(frozen=True)
class StreamingFallbackResult:
    first_chunk: ChatCompletionStreamChunk
    stream: AsyncIterator[ChatCompletionStreamChunk]
    target: RouteTarget
    attempts: list[ProviderAttemptResult]

    @property
    def fallback_used(self) -> bool:
        return len(self.attempts) > 1


class AllProvidersFailed(Exception):
    def __init__(self, attempts: list[ProviderAttemptResult]) -> None:
        super().__init__("All providers failed")
        self.attempts = attempts


async def call_with_fallback(
    *,
    targets: list[RouteTarget],
    messages: list[dict[str, str]],
    options: dict[str, Any],
    provider_credentials: dict[str, Any] | None = None,
) -> FallbackResult:
    attempts: list[ProviderAttemptResult] = []

    for target in targets:
        started = perf_counter()
        try:
            response = await target.provider.chat_completion(
                model=target.provider_model,
                messages=messages,
                options=_options_for_target(options, target, provider_credentials),
            )
        except ProviderError as exc:
            attempts.append(
                ProviderAttemptResult(
                    target=target,
                    status="error",
                    latency_ms=int((perf_counter() - started) * 1000),
                    error_message=str(exc),
                )
            )
            continue

        attempts.append(
            ProviderAttemptResult(
                target=target,
                status="success",
                latency_ms=int((perf_counter() - started) * 1000),
            )
        )
        return FallbackResult(response=response, target=target, attempts=attempts)

    raise AllProvidersFailed(attempts)


async def call_stream_with_fallback(
    *,
    targets: list[RouteTarget],
    messages: list[dict[str, str]],
    options: dict[str, Any],
    provider_credentials: dict[str, Any] | None = None,
) -> StreamingFallbackResult:
    attempts: list[ProviderAttemptResult] = []

    for target in targets:
        started = perf_counter()
        try:
            stream = target.provider.stream_chat_completion(
                model=target.provider_model,
                messages=messages,
                options=_options_for_target(options, target, provider_credentials),
            )
            first_chunk = await anext(stream)
        except (ProviderError, StopAsyncIteration) as exc:
            attempts.append(
                ProviderAttemptResult(
                    target=target,
                    status="error",
                    latency_ms=int((perf_counter() - started) * 1000),
                    error_message=str(exc) or "Provider stream ended before first chunk",
                )
            )
            continue

        attempts.append(
            ProviderAttemptResult(
                target=target,
                status="success",
                latency_ms=int((perf_counter() - started) * 1000),
            )
        )
        return StreamingFallbackResult(
            first_chunk=first_chunk,
            stream=stream,
            target=target,
            attempts=attempts,
        )

    raise AllProvidersFailed(attempts)


def _options_for_target(
    options: dict[str, Any],
    target: RouteTarget,
    provider_credentials: dict[str, Any] | None,
) -> dict[str, Any]:
    next_options = dict(options)
    credential = (provider_credentials or {}).get(target.provider_name)
    if credential:
        next_options["_gateway_provider_api_key"] = credential.api_key
        next_options["_gateway_provider_base_url"] = credential.base_url
    return next_options

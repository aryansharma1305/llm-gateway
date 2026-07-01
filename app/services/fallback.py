from dataclasses import dataclass
from time import perf_counter
from typing import Any

from app.providers import ProviderError
from app.schemas import ChatCompletionResponse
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


class AllProvidersFailed(Exception):
    def __init__(self, attempts: list[ProviderAttemptResult]) -> None:
        super().__init__("All providers failed")
        self.attempts = attempts


async def call_with_fallback(
    *,
    targets: list[RouteTarget],
    messages: list[dict[str, str]],
    options: dict[str, Any],
) -> FallbackResult:
    attempts: list[ProviderAttemptResult] = []

    for target in targets:
        started = perf_counter()
        try:
            response = await target.provider.chat_completion(
                model=target.provider_model,
                messages=messages,
                options=options,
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

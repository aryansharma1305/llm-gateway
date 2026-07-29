from collections.abc import AsyncIterator
from typing import Any

from openai import AsyncOpenAI, OpenAIError

from app.config import get_settings
from app.providers.base import BaseProvider, ProviderError, sanitized_provider_error
from app.schemas import ChatCompletionResponse, ChatCompletionStreamChunk


class OpenAIProvider(BaseProvider):
    name = "openai"

    def __init__(self) -> None:
        settings = get_settings()
        if not settings.openai_api_key:
            self.client: AsyncOpenAI | None = None
        else:
            self.client = AsyncOpenAI(
                api_key=settings.openai_api_key,
                timeout=settings.provider_timeout_seconds,
            )

    async def chat_completion(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        options: dict[str, Any],
    ) -> ChatCompletionResponse:
        client = self._client_from_options(options)
        if client is None:
            raise ProviderError("OPENAI_API_KEY is not configured")
        upstream_options = _strip_gateway_options(options)

        try:
            response = await client.chat.completions.create(
                model=model,
                messages=messages,  # type: ignore[arg-type]
                **upstream_options,
            )
        except OpenAIError as exc:
            raise ProviderError(sanitized_provider_error(exc)) from exc

        return ChatCompletionResponse.model_validate(response.model_dump())

    async def stream_chat_completion(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        options: dict[str, Any],
    ) -> AsyncIterator[ChatCompletionStreamChunk]:
        client = self._client_from_options(options)
        if client is None:
            raise ProviderError("OPENAI_API_KEY is not configured")
        upstream_options = _strip_gateway_options(options)

        try:
            stream = await client.chat.completions.create(
                model=model,
                messages=messages,  # type: ignore[arg-type]
                stream=True,
                **upstream_options,
            )
            async for chunk in stream:
                yield ChatCompletionStreamChunk.model_validate(chunk.model_dump())
        except OpenAIError as exc:
            raise ProviderError(sanitized_provider_error(exc)) from exc

    def _client_from_options(self, options: dict[str, Any]) -> AsyncOpenAI | None:
        api_key = options.get("_gateway_provider_api_key")
        base_url = options.get("_gateway_provider_base_url")
        if api_key:
            kwargs: dict[str, Any] = {
                "api_key": api_key,
                "timeout": get_settings().provider_timeout_seconds,
            }
            if base_url:
                kwargs["base_url"] = base_url
            return AsyncOpenAI(**kwargs)
        return self.client


def _strip_gateway_options(options: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in options.items() if not key.startswith("_gateway_")}

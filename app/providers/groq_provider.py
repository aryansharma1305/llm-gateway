from collections.abc import AsyncIterator
from typing import Any

from openai import AsyncOpenAI, OpenAIError

from app.config import get_settings
from app.providers.base import BaseProvider, ProviderError
from app.schemas import ChatCompletionResponse, ChatCompletionStreamChunk


class GroqProvider(BaseProvider):
    name = "groq"

    def __init__(self) -> None:
        settings = get_settings()
        if not settings.groq_api_key:
            self.client: AsyncOpenAI | None = None
        else:
            self.client = AsyncOpenAI(
                api_key=settings.groq_api_key,
                base_url=settings.groq_base_url,
                timeout=settings.provider_timeout_seconds,
            )

    async def chat_completion(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        options: dict[str, Any],
    ) -> ChatCompletionResponse:
        if self.client is None:
            raise ProviderError("GROQ_API_KEY is not configured")

        try:
            response = await self.client.chat.completions.create(
                model=model,
                messages=messages,  # type: ignore[arg-type]
                **options,
            )
        except OpenAIError as exc:
            raise ProviderError(str(exc)) from exc

        return ChatCompletionResponse.model_validate(response.model_dump())

    async def stream_chat_completion(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        options: dict[str, Any],
    ) -> AsyncIterator[ChatCompletionStreamChunk]:
        if self.client is None:
            raise ProviderError("GROQ_API_KEY is not configured")

        try:
            stream = await self.client.chat.completions.create(
                model=model,
                messages=messages,  # type: ignore[arg-type]
                stream=True,
                **options,
            )
            async for chunk in stream:
                yield ChatCompletionStreamChunk.model_validate(chunk.model_dump())
        except OpenAIError as exc:
            raise ProviderError(str(exc)) from exc

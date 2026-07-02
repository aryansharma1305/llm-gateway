from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from typing import Any

from app.schemas import ChatCompletionResponse, ChatCompletionStreamChunk


class ProviderError(Exception):
    """Raised when a provider call fails in a retryable or upstream-specific way."""


class BaseProvider(ABC):
    name: str

    @abstractmethod
    async def chat_completion(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        options: dict[str, Any],
    ) -> ChatCompletionResponse:
        raise NotImplementedError

    def stream_chat_completion(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        options: dict[str, Any],
    ) -> AsyncIterator[ChatCompletionStreamChunk]:
        raise ProviderError(f"{self.name} does not support streaming yet")

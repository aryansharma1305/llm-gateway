from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
import re
from typing import Any

from app.schemas import ChatCompletionResponse, ChatCompletionStreamChunk


class ProviderError(Exception):
    """Raised when a provider call fails in a retryable or upstream-specific way."""


def sanitized_provider_error(error: Exception) -> str:
    message = str(error)
    message = re.sub(r"([?&](?:key|api_key|token)=)[^&\s]+", r"\1[redacted]", message, flags=re.IGNORECASE)
    message = re.sub(r"\b(?:sk-|gh[pousr]_)[A-Za-z0-9_\-]{12,}\b", "[redacted]", message)
    return message[:1000]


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

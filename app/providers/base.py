from abc import ABC, abstractmethod
from typing import Any

from app.schemas import ChatCompletionResponse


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

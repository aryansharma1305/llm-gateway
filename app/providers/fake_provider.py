import time
from typing import Any
from uuid import uuid4

from app.providers.base import BaseProvider, ProviderError
from app.schemas import ChatCompletionChoice, ChatCompletionResponse, ChatCompletionUsage, ChatMessage


class FakeProvider(BaseProvider):
    name = "fake"

    async def chat_completion(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        options: dict[str, Any],
    ) -> ChatCompletionResponse:
        prompt_tokens = sum(len(message.get("content", "").split()) for message in messages)
        reply = "Fake provider response. Configure a real provider when you are ready."
        completion_tokens = len(reply.split())

        return ChatCompletionResponse(
            id=f"chatcmpl-{uuid4().hex}",
            created=int(time.time()),
            model=model,
            choices=[
                ChatCompletionChoice(
                    index=0,
                    message=ChatMessage(role="assistant", content=reply),
                    finish_reason="stop",
                )
            ],
            usage=ChatCompletionUsage(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=prompt_tokens + completion_tokens,
            ),
        )


class FakeFailingProvider(BaseProvider):
    name = "fake_error"

    async def chat_completion(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        options: dict[str, Any],
    ) -> ChatCompletionResponse:
        raise ProviderError("Intentional fake provider failure")

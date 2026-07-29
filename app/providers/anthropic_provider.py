import time
from typing import Any
from uuid import uuid4

import httpx

from app.config import get_settings
from app.providers.base import BaseProvider, ProviderError, sanitized_provider_error
from app.schemas import ChatCompletionChoice, ChatCompletionResponse, ChatCompletionUsage, ChatMessage


class AnthropicProvider(BaseProvider):
    name = "anthropic"

    def __init__(self) -> None:
        settings = get_settings()
        self.api_key = settings.anthropic_api_key
        self.base_url = settings.anthropic_base_url.rstrip("/")
        self.timeout = settings.provider_timeout_seconds

    async def chat_completion(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        options: dict[str, Any],
    ) -> ChatCompletionResponse:
        api_key = options.get("_gateway_provider_api_key") or self.api_key
        base_url = (options.get("_gateway_provider_base_url") or self.base_url).rstrip("/")
        if not api_key:
            raise ProviderError("ANTHROPIC_API_KEY is not configured")

        payload = self._build_payload(model=model, messages=messages, options=options)
        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(f"{base_url}/v1/messages", headers=headers, json=payload)
                response.raise_for_status()
        except httpx.HTTPError as exc:
            raise ProviderError(sanitized_provider_error(exc)) from exc

        return self._normalize_response(response.json(), fallback_model=model)

    def _build_payload(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        options: dict[str, Any],
    ) -> dict[str, Any]:
        system_messages = [message["content"] for message in messages if message["role"] == "system"]
        provider_messages = [
            {"role": message["role"], "content": message["content"]}
            for message in messages
            if message["role"] in {"user", "assistant"}
        ]

        payload: dict[str, Any] = {
            "model": model,
            "messages": provider_messages,
            "max_tokens": options.get("max_tokens", 1024),
        }
        if system_messages:
            payload["system"] = "\n\n".join(system_messages)
        if "temperature" in options:
            payload["temperature"] = options["temperature"]
        if "top_p" in options:
            payload["top_p"] = options["top_p"]
        return payload

    def _normalize_response(self, payload: dict[str, Any], *, fallback_model: str) -> ChatCompletionResponse:
        text = "".join(
            block.get("text", "")
            for block in payload.get("content", [])
            if block.get("type") == "text"
        )
        usage = payload.get("usage", {})
        input_tokens = int(usage.get("input_tokens", 0))
        output_tokens = int(usage.get("output_tokens", 0))

        return ChatCompletionResponse(
            id=payload.get("id", f"chatcmpl-{uuid4().hex}"),
            created=int(time.time()),
            model=payload.get("model", fallback_model),
            choices=[
                ChatCompletionChoice(
                    index=0,
                    message=ChatMessage(role="assistant", content=text),
                    finish_reason=payload.get("stop_reason") or "stop",
                )
            ],
            usage=ChatCompletionUsage(
                prompt_tokens=input_tokens,
                completion_tokens=output_tokens,
                total_tokens=input_tokens + output_tokens,
            ),
        )

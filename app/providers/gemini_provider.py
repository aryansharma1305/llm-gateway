import time
from typing import Any
from urllib.parse import quote
from uuid import uuid4

import httpx

from app.config import get_settings
from app.providers.base import BaseProvider, ProviderError, sanitized_provider_error
from app.schemas import ChatCompletionChoice, ChatCompletionResponse, ChatCompletionUsage, ChatMessage


class GeminiProvider(BaseProvider):
    name = "gemini"

    def __init__(self) -> None:
        settings = get_settings()
        self.api_key = settings.gemini_api_key
        self.base_url = settings.gemini_base_url.rstrip("/")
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
            raise ProviderError("GEMINI_API_KEY is not configured")

        model_path = quote(model, safe="")
        url = f"{base_url}/v1beta/models/{model_path}:generateContent"
        payload = self._build_payload(messages=messages, options=options)

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(url, params={"key": api_key}, json=payload)
                response.raise_for_status()
        except httpx.HTTPError as exc:
            raise ProviderError(sanitized_provider_error(exc)) from exc

        return self._normalize_response(response.json(), fallback_model=model)

    def _build_payload(self, *, messages: list[dict[str, str]], options: dict[str, Any]) -> dict[str, Any]:
        system_text = "\n\n".join(message["content"] for message in messages if message["role"] == "system")
        contents = []
        for message in messages:
            if message["role"] == "system":
                continue
            role = "model" if message["role"] == "assistant" else "user"
            contents.append({"role": role, "parts": [{"text": message["content"]}]})

        payload: dict[str, Any] = {"contents": contents}
        if system_text:
            payload["systemInstruction"] = {"parts": [{"text": system_text}]}

        generation_config: dict[str, Any] = {}
        if "temperature" in options:
            generation_config["temperature"] = options["temperature"]
        if "top_p" in options:
            generation_config["topP"] = options["top_p"]
        if "max_tokens" in options:
            generation_config["maxOutputTokens"] = options["max_tokens"]
        if generation_config:
            payload["generationConfig"] = generation_config
        return payload

    def _normalize_response(self, payload: dict[str, Any], *, fallback_model: str) -> ChatCompletionResponse:
        candidate = (payload.get("candidates") or [{}])[0]
        content = candidate.get("content", {})
        text = "".join(part.get("text", "") for part in content.get("parts", []))
        usage = payload.get("usageMetadata", {})
        input_tokens = int(usage.get("promptTokenCount", 0))
        output_tokens = int(usage.get("candidatesTokenCount", 0))
        total_tokens = int(usage.get("totalTokenCount", input_tokens + output_tokens))

        return ChatCompletionResponse(
            id=f"chatcmpl-{uuid4().hex}",
            created=int(time.time()),
            model=fallback_model,
            choices=[
                ChatCompletionChoice(
                    index=0,
                    message=ChatMessage(role="assistant", content=text),
                    finish_reason=candidate.get("finishReason", "stop").lower(),
                )
            ],
            usage=ChatCompletionUsage(
                prompt_tokens=input_tokens,
                completion_tokens=output_tokens,
                total_tokens=total_tokens,
            ),
        )

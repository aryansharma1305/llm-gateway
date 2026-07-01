from app.providers.anthropic_provider import AnthropicProvider
from app.providers.gemini_provider import GeminiProvider


def test_anthropic_response_normalizes_to_openai_shape():
    provider = AnthropicProvider()

    response = provider._normalize_response(
        {
            "id": "msg_123",
            "model": "claude-3-haiku-20240307",
            "content": [{"type": "text", "text": "hello from anthropic"}],
            "stop_reason": "end_turn",
            "usage": {"input_tokens": 4, "output_tokens": 3},
        },
        fallback_model="claude-3-haiku-20240307",
    )

    assert response.id == "msg_123"
    assert response.object == "chat.completion"
    assert response.choices[0].message.content == "hello from anthropic"
    assert response.usage.prompt_tokens == 4
    assert response.usage.completion_tokens == 3
    assert response.usage.total_tokens == 7


def test_gemini_response_normalizes_to_openai_shape():
    provider = GeminiProvider()

    response = provider._normalize_response(
        {
            "candidates": [
                {
                    "content": {"parts": [{"text": "hello from gemini"}]},
                    "finishReason": "STOP",
                }
            ],
            "usageMetadata": {
                "promptTokenCount": 5,
                "candidatesTokenCount": 4,
                "totalTokenCount": 9,
            },
        },
        fallback_model="gemini-1.5-flash",
    )

    assert response.object == "chat.completion"
    assert response.model == "gemini-1.5-flash"
    assert response.choices[0].message.content == "hello from gemini"
    assert response.choices[0].finish_reason == "stop"
    assert response.usage.total_tokens == 9

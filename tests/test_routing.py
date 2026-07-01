from app.services.router import ModelRouter


def test_router_registers_phase_two_providers():
    router = ModelRouter()

    assert router.resolve("claude-haiku").provider_name == "anthropic"
    assert router.resolve("gemini-flash").provider_name == "gemini"
    assert router.resolve("groq-llama").provider_name == "groq"


def test_model_listing_includes_phase_two_aliases():
    aliases = ModelRouter().list_model_aliases()

    assert "claude-haiku" in aliases
    assert "gemini-flash" in aliases
    assert "groq-llama" in aliases


def test_router_resolves_fallback_chain():
    chain = ModelRouter().resolve_chain("fake-fallback")

    assert [target.provider_name for target in chain] == ["fake_error", "fake"]
    assert [target.provider_model for target in chain] == ["fake-error-model", "fake-chat-model"]

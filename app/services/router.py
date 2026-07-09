from dataclasses import dataclass
from decimal import Decimal

from app.config import load_model_config
from typing import Any

from app.providers import (
    AnthropicProvider,
    BaseProvider,
    FakeFailingProvider,
    FakeProvider,
    GeminiProvider,
    GroqProvider,
    OpenAIProvider,
)


@dataclass(frozen=True)
class RouteTarget:
    alias: str
    provider_name: str
    provider_model: str
    provider: BaseProvider
    input_rate_per_1m: Decimal
    output_rate_per_1m: Decimal


class ModelRouter:
    def __init__(self) -> None:
        self.providers: dict[str, BaseProvider] = {
            "fake": FakeProvider(),
            "fake_error": FakeFailingProvider(),
            "openai": OpenAIProvider(),
            "anthropic": AnthropicProvider(),
            "gemini": GeminiProvider(),
            "groq": GroqProvider(),
        }
        self.config = load_model_config()

    def list_model_aliases(self) -> list[str]:
        return sorted(self.config["models"].keys())

    def resolve(self, alias: str) -> RouteTarget:
        return self.resolve_chain(alias)[0]

    def resolve_chain(self, alias: str) -> list[RouteTarget]:
        model_config = self.config["models"].get(alias)
        if not model_config:
            raise KeyError(alias)

        targets = [self._build_target(alias=alias, model_config=model_config)]
        for fallback_config in model_config.get("fallback", []):
            targets.append(self._build_target(alias=alias, model_config=fallback_config))

        return targets

    def _build_target(self, *, alias: str, model_config: dict[str, Any]) -> RouteTarget:
        provider_name = model_config["provider"]
        provider = self.providers.get(provider_name)
        if provider is None:
            raise KeyError(f"Provider not registered: {provider_name}")

        return RouteTarget(
            alias=alias,
            provider_name=provider_name,
            provider_model=model_config["model"],
            provider=provider,
            input_rate_per_1m=Decimal(str(model_config.get("input_rate_per_1m", "0"))),
            output_rate_per_1m=Decimal(str(model_config.get("output_rate_per_1m", "0"))),
        )

    def build_target(
        self,
        *,
        alias: str,
        provider_name: str,
        provider_model: str,
        input_rate_per_1m: Decimal | str = Decimal("0"),
        output_rate_per_1m: Decimal | str = Decimal("0"),
    ) -> RouteTarget:
        provider = self.providers.get(provider_name)
        if provider is None:
            raise KeyError(f"Provider not registered: {provider_name}")
        return RouteTarget(
            alias=alias,
            provider_name=provider_name,
            provider_model=provider_model,
            provider=provider,
            input_rate_per_1m=Decimal(str(input_rate_per_1m)),
            output_rate_per_1m=Decimal(str(output_rate_per_1m)),
        )

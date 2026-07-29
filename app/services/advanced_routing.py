from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import LlmRequest, ModelAlias, ModelFallback, ProviderRate
from app.services.router import ModelRouter, RouteTarget


async def resolve_org_route_chain(
    session: AsyncSession,
    *,
    organization_id: str,
    alias: str,
    model_router: ModelRouter,
) -> list[RouteTarget] | None:
    model_alias = await session.scalar(
        select(ModelAlias).where(
            ModelAlias.organization_id == organization_id,
            ModelAlias.alias == alias,
            ModelAlias.enabled.is_(True),
        )
    )
    if not model_alias:
        return None
    fallbacks = (
        await session.scalars(
            select(ModelFallback)
            .where(ModelFallback.model_alias_id == model_alias.id)
            .order_by(ModelFallback.priority.asc())
        )
    ).all()
    specs = [
        (model_alias.primary_provider, model_alias.primary_model, 100, 0),
        *[(fallback.provider, fallback.model, fallback.weight, fallback.priority) for fallback in fallbacks],
    ]
    rates = await _rate_map(session, specs)
    if model_alias.routing_strategy == "weighted":
        specs = sorted(specs, key=lambda spec: (-spec[2], spec[3]))
    elif model_alias.routing_strategy == "cheapest":
        specs = sorted(specs, key=lambda spec: rates.get((spec[0], spec[1]), Decimal("0")))
    elif model_alias.routing_strategy == "fastest":
        latencies = await _latency_map(session, organization_id=organization_id, alias=alias, specs=specs)
        specs = sorted(
            specs,
            key=lambda spec: (
                latencies.get((spec[0], spec[1])) is None,
                latencies.get((spec[0], spec[1]), 0),
                spec[3],
            ),
        )
    else:
        specs = sorted(specs, key=lambda spec: spec[3])

    return [
        model_router.build_target(
            alias=alias,
            provider_name=provider,
            provider_model=model,
            input_rate_per_1m=rates.get((provider, model), Decimal("0")),
            output_rate_per_1m=rates.get((provider, model), Decimal("0")),
        )
        for provider, model, _, _ in specs
    ]


async def upsert_model_alias(
    session: AsyncSession,
    *,
    organization_id: str,
    payload,
) -> ModelAlias:
    model_alias = await session.scalar(
        select(ModelAlias).where(ModelAlias.organization_id == organization_id, ModelAlias.alias == payload.alias)
    )
    if model_alias:
        model_alias.primary_provider = payload.primary_provider
        model_alias.primary_model = payload.primary_model
        model_alias.routing_strategy = payload.routing_strategy
        model_alias.enabled = payload.enabled
        await session.execute(delete(ModelFallback).where(ModelFallback.model_alias_id == model_alias.id))
    else:
        model_alias = ModelAlias(
            organization_id=organization_id,
            alias=payload.alias,
            primary_provider=payload.primary_provider,
            primary_model=payload.primary_model,
            routing_strategy=payload.routing_strategy,
            enabled=payload.enabled,
        )
        session.add(model_alias)
        await session.flush()

    for target in payload.fallback:
        session.add(
            ModelFallback(
                model_alias_id=model_alias.id,
                provider=target.provider,
                model=target.model,
                priority=target.priority,
                weight=target.weight,
            )
        )
    await session.commit()
    return model_alias


async def _rate_map(session: AsyncSession, specs: list[tuple[str, str, int, int]]) -> dict[tuple[str, str], Decimal]:
    keys = {(provider, model) for provider, model, _, _ in specs}
    if not keys:
        return {}
    rates = (
        await session.scalars(
            select(ProviderRate).where(
                ProviderRate.provider.in_([provider for provider, _ in keys]),
                ProviderRate.model.in_([model for _, model in keys]),
            )
        )
    ).all()
    return {
        (rate.provider, rate.model): Decimal(str(rate.input_rate_per_1m)) + Decimal(str(rate.output_rate_per_1m))
        for rate in rates
    }


async def _latency_map(
    session: AsyncSession,
    *,
    organization_id: str,
    alias: str,
    specs: list[tuple[str, str, int, int]],
) -> dict[tuple[str, str], float]:
    keys = {(provider, model) for provider, model, _, _ in specs}
    if not keys:
        return {}
    rows = (
        await session.execute(
            select(LlmRequest.provider, LlmRequest.provider_model, func.avg(LlmRequest.latency_ms))
            .where(
                LlmRequest.organization_id == organization_id,
                LlmRequest.model_alias == alias,
                LlmRequest.status == "success",
                LlmRequest.provider.in_([provider for provider, _ in keys]),
                LlmRequest.provider_model.in_([model for _, model in keys]),
            )
            .group_by(LlmRequest.provider, LlmRequest.provider_model)
        )
    ).all()
    return {(provider, model): float(avg_latency) for provider, model, avg_latency in rows}


def model_alias_response(model_alias: ModelAlias, fallbacks: list[ModelFallback]) -> dict[str, object]:
    return {
        "id": model_alias.id,
        "alias": model_alias.alias,
        "routing_strategy": model_alias.routing_strategy,
        "primary_provider": model_alias.primary_provider,
        "primary_model": model_alias.primary_model,
        "enabled": model_alias.enabled,
        "fallback": [
            {
                "provider": fallback.provider,
                "model": fallback.model,
                "priority": fallback.priority,
                "weight": fallback.weight,
            }
            for fallback in fallbacks
        ],
        "created_at": model_alias.created_at.isoformat(),
    }

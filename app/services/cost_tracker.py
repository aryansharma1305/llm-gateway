from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ProviderRate


def calculate_cost(
    *,
    input_tokens: int,
    output_tokens: int,
    input_rate_per_1m: Decimal,
    output_rate_per_1m: Decimal,
) -> Decimal:
    input_cost = Decimal(input_tokens) / Decimal(1_000_000) * input_rate_per_1m
    output_cost = Decimal(output_tokens) / Decimal(1_000_000) * output_rate_per_1m
    return input_cost + output_cost


async def get_provider_rate(
    session: AsyncSession,
    *,
    provider: str,
    model: str,
) -> ProviderRate | None:
    return await session.scalar(
        select(ProviderRate).where(
            ProviderRate.provider == provider,
            ProviderRate.model == model,
        )
    )

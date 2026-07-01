from fastapi import APIRouter, Response
from sqlalchemy import case, func, select

from app.db.models import LlmRequest
from app.db.session import AsyncSessionLocal

router = APIRouter()


@router.get("/metrics")
async def metrics() -> Response:
    async with AsyncSessionLocal() as session:
        row = (
            await session.execute(
                select(
                    func.count(LlmRequest.id),
                    func.coalesce(func.sum(LlmRequest.estimated_cost_usd), 0),
                    func.coalesce(func.sum(case((LlmRequest.cache_hit.is_(True), 1), else_=0)), 0),
                    func.coalesce(func.sum(case((LlmRequest.status == "error", 1), else_=0)), 0),
                    func.coalesce(func.avg(LlmRequest.latency_ms), 0),
                )
            )
        ).one()

    total_requests = int(row[0] or 0)
    body = "\n".join(
        [
            "# HELP llm_gateway_requests_total Total logged LLM requests.",
            "# TYPE llm_gateway_requests_total counter",
            f"llm_gateway_requests_total {total_requests}",
            "# HELP llm_gateway_cost_usd_total Total estimated LLM cost in USD.",
            "# TYPE llm_gateway_cost_usd_total counter",
            f"llm_gateway_cost_usd_total {row[1] or 0}",
            "# HELP llm_gateway_cache_hits_total Total cached LLM responses.",
            "# TYPE llm_gateway_cache_hits_total counter",
            f"llm_gateway_cache_hits_total {int(row[2] or 0)}",
            "# HELP llm_gateway_errors_total Total failed LLM requests.",
            "# TYPE llm_gateway_errors_total counter",
            f"llm_gateway_errors_total {int(row[3] or 0)}",
            "# HELP llm_gateway_latency_ms_average Average logged request latency in milliseconds.",
            "# TYPE llm_gateway_latency_ms_average gauge",
            f"llm_gateway_latency_ms_average {float(row[4] or 0):.2f}",
            "",
        ]
    )
    return Response(content=body, media_type="text/plain; version=0.0.4")

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AlertEvent, AlertPolicy, LlmRequest, ProviderAttempt
from app.services.usage import money


async def evaluate_alert_policies(
    session: AsyncSession,
    *,
    organization_id: str,
) -> list[AlertEvent]:
    policies = (
        await session.scalars(
            select(AlertPolicy).where(
                AlertPolicy.organization_id == organization_id,
                AlertPolicy.enabled.is_(True),
            )
        )
    ).all()
    events = []
    for policy in policies:
        value, details = await _metric_value(session, organization_id=organization_id, policy=policy)
        threshold = Decimal(str(policy.threshold))
        if value < threshold:
            continue
        event = AlertEvent(
            organization_id=organization_id,
            policy_id=policy.id,
            metric=policy.metric,
            value=value,
            threshold=threshold,
            channel=policy.channel,
            status="triggered",
            details_json=json.dumps(details, separators=(",", ":")),
        )
        policy.last_triggered_at = datetime.now(UTC)
        session.add(event)
        events.append(event)
    await session.commit()
    return events


async def _metric_value(
    session: AsyncSession,
    *,
    organization_id: str,
    policy: AlertPolicy,
) -> tuple[Decimal, dict[str, object]]:
    since = datetime.now(UTC) - timedelta(minutes=policy.window_minutes)
    if policy.metric == "budget":
        value = await session.scalar(
            select(func.coalesce(func.sum(LlmRequest.billable_cost_usd), 0)).where(
                LlmRequest.organization_id == organization_id,
                LlmRequest.created_at >= since,
            )
        )
        cost = Decimal(str(value or 0))
        return cost, {"window_minutes": policy.window_minutes, "billable_cost_usd": money(cost)}

    if policy.metric == "latency":
        value = await session.scalar(
            select(func.coalesce(func.avg(LlmRequest.latency_ms), 0)).where(
                LlmRequest.organization_id == organization_id,
                LlmRequest.created_at >= since,
            )
        )
        latency = Decimal(str(round(float(value or 0), 2)))
        return latency, {"window_minutes": policy.window_minutes, "average_latency_ms": float(latency)}

    if policy.metric == "error_rate":
        row = (
            await session.execute(
                select(
                    func.count(LlmRequest.id),
                    func.coalesce(func.sum(case((LlmRequest.status == "error", 1), else_=0)), 0),
                ).where(
                    LlmRequest.organization_id == organization_id,
                    LlmRequest.created_at >= since,
                )
            )
        ).one()
        total = int(row[0] or 0)
        errors = int(row[1] or 0)
        rate = Decimal("0") if total == 0 else Decimal(str(round(errors / total, 6)))
        return rate, {"window_minutes": policy.window_minutes, "requests": total, "errors": errors}

    row = (
        await session.execute(
            select(
                func.count(ProviderAttempt.id),
                func.coalesce(func.sum(case((ProviderAttempt.status == "error", 1), else_=0)), 0),
            ).where(
                ProviderAttempt.organization_id == organization_id,
                ProviderAttempt.created_at >= since,
            )
        )
    ).one()
    attempts = int(row[0] or 0)
    failures = int(row[1] or 0)
    return Decimal(failures), {"window_minutes": policy.window_minutes, "attempts": attempts, "failures": failures}


def alert_policy_response(policy: AlertPolicy) -> dict[str, object]:
    return {
        "id": policy.id,
        "name": policy.name,
        "metric": policy.metric,
        "threshold": money(policy.threshold),
        "window_minutes": policy.window_minutes,
        "channel": policy.channel,
        "target": policy.target,
        "enabled": policy.enabled,
        "last_triggered_at": policy.last_triggered_at.isoformat() if policy.last_triggered_at else None,
        "created_at": policy.created_at.isoformat(),
    }


def alert_event_response(event: AlertEvent) -> dict[str, object]:
    details = {}
    if event.details_json:
        try:
            details = json.loads(event.details_json)
        except json.JSONDecodeError:
            details = {}
    return {
        "id": event.id,
        "policy_id": event.policy_id,
        "metric": event.metric,
        "value": money(event.value),
        "threshold": money(event.threshold),
        "channel": event.channel,
        "status": event.status,
        "details": details,
        "created_at": event.created_at.isoformat(),
    }

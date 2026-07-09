from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.models import ApiKey, LlmRequest, Organization, ProviderCredential
from app.services.usage import money


@dataclass(frozen=True)
class Plan:
    id: str
    name: str
    monthly_price_usd: int | None
    monthly_request_limit: int | None
    monthly_cost_limit_usd: Decimal | None
    api_key_limit: int | None
    provider_limit: int | None
    seat_limit: int | None
    features: list[str]


PLAN_CATALOG: dict[str, Plan] = {
    "development": Plan(
        id="development",
        name="Development",
        monthly_price_usd=None,
        monthly_request_limit=None,
        monthly_cost_limit_usd=None,
        api_key_limit=None,
        provider_limit=None,
        seat_limit=None,
        features=["Local development", "Unlimited test traffic", "Bootstrap access"],
    ),
    "free": Plan(
        id="free",
        name="Free",
        monthly_price_usd=0,
        monthly_request_limit=10_000,
        monthly_cost_limit_usd=Decimal("25"),
        api_key_limit=3,
        provider_limit=1,
        seat_limit=3,
        features=["10k requests/month", "1 provider credential", "3 API keys"],
    ),
    "pro": Plan(
        id="pro",
        name="Pro",
        monthly_price_usd=49,
        monthly_request_limit=1_000_000,
        monthly_cost_limit_usd=Decimal("500"),
        api_key_limit=25,
        provider_limit=4,
        seat_limit=10,
        features=["1M requests/month", "All core providers", "Request logs", "Guardrails"],
    ),
    "team": Plan(
        id="team",
        name="Team",
        monthly_price_usd=199,
        monthly_request_limit=10_000_000,
        monthly_cost_limit_usd=Decimal("5000"),
        api_key_limit=100,
        provider_limit=12,
        seat_limit=50,
        features=["10M requests/month", "Advanced observability", "Higher limits", "Team controls"],
    ),
    "enterprise": Plan(
        id="enterprise",
        name="Enterprise",
        monthly_price_usd=None,
        monthly_request_limit=None,
        monthly_cost_limit_usd=None,
        api_key_limit=None,
        provider_limit=None,
        seat_limit=None,
        features=["Custom limits", "SAML/SCIM ready", "Security review", "Dedicated support"],
    ),
}

BLOCKING_BILLING_STATUSES = {"canceled", "unpaid", "incomplete_expired"}


def plan_for(plan_id: str | None) -> Plan:
    return PLAN_CATALOG.get(plan_id or "free", PLAN_CATALOG["free"])


def current_billing_period(now: datetime | None = None) -> tuple[datetime, datetime]:
    current = now or datetime.now(UTC)
    start = current.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if start.month == 12:
        end = start.replace(year=start.year + 1, month=1)
    else:
        end = start.replace(month=start.month + 1)
    return start, end


async def billing_summary_for_org(session: AsyncSession, organization: Organization) -> dict[str, Any]:
    plan = plan_for(organization.plan)
    period_start, period_end = current_billing_period()
    requests, provider_cost, billable_cost = await _usage_for_period(
        session,
        organization_id=organization.id,
        period_start=period_start,
        period_end=period_end,
    )
    gross_margin = billable_cost - provider_cost
    active_keys = await active_api_key_count(session, organization.id)
    configured_providers = await provider_credential_count(session, organization.id)

    return {
        "organization": {
            "id": organization.id,
            "name": organization.name,
            "slug": organization.slug,
            "plan": organization.plan,
            "billing_status": organization.billing_status,
            "stripe_customer_id": organization.stripe_customer_id,
            "stripe_subscription_id": organization.stripe_subscription_id,
        },
        "current_plan": _plan_response(plan),
        "plans": [_plan_response(item) for item in PLAN_CATALOG.values() if item.id != "development"],
        "period": {"start": period_start.isoformat(), "end": period_end.isoformat()},
        "usage": {
            "requests": requests,
            "cost_usd": money(billable_cost),
            "provider_cost_usd": money(provider_cost),
            "billable_cost_usd": money(billable_cost),
            "gross_margin_usd": money(gross_margin),
            "api_keys": active_keys,
            "provider_credentials": configured_providers,
        },
        "limits": {
            "monthly_requests": plan.monthly_request_limit,
            "monthly_cost_usd": money(plan.monthly_cost_limit_usd) if plan.monthly_cost_limit_usd is not None else None,
            "api_keys": plan.api_key_limit,
            "provider_credentials": plan.provider_limit,
            "seats": plan.seat_limit,
        },
        "utilization": {
            "requests": _ratio(requests, plan.monthly_request_limit),
            "cost": _ratio(billable_cost, plan.monthly_cost_limit_usd),
            "api_keys": _ratio(active_keys, plan.api_key_limit),
            "provider_credentials": _ratio(configured_providers, plan.provider_limit),
        },
    }


async def ensure_can_create_api_key(session: AsyncSession, organization: Organization) -> None:
    plan = plan_for(organization.plan)
    if plan.api_key_limit is None:
        return
    count = await active_api_key_count(session, organization.id)
    if count >= plan.api_key_limit:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=f"{plan.name} plan allows {plan.api_key_limit} active API keys. Upgrade to create more.",
        )


async def ensure_can_create_provider_credential(session: AsyncSession, organization: Organization, provider: str) -> None:
    existing = await session.scalar(
        select(ProviderCredential).where(
            ProviderCredential.organization_id == organization.id,
            ProviderCredential.provider == provider,
        )
    )
    if existing:
        return
    plan = plan_for(organization.plan)
    if plan.provider_limit is None:
        return
    count = await provider_credential_count(session, organization.id)
    if count >= plan.provider_limit:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=f"{plan.name} plan allows {plan.provider_limit} provider credentials. Upgrade to add more.",
        )


async def ensure_gateway_billing_access(session: AsyncSession, organization: Organization) -> None:
    if organization.billing_status in BLOCKING_BILLING_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="Organization billing is inactive. Update billing to resume gateway traffic.",
        )

    plan = plan_for(organization.plan)
    if plan.monthly_request_limit is None and plan.monthly_cost_limit_usd is None:
        return

    period_start, period_end = current_billing_period()
    requests, provider_cost, billable_cost = await _usage_for_period(
        session,
        organization_id=organization.id,
        period_start=period_start,
        period_end=period_end,
    )
    if plan.monthly_request_limit is not None and requests >= plan.monthly_request_limit:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="Monthly request limit reached. Upgrade your plan to continue.",
        )
    if plan.monthly_cost_limit_usd is not None and billable_cost >= plan.monthly_cost_limit_usd:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="Monthly spend limit reached. Upgrade your plan to continue.",
        )


async def create_checkout_session(session: AsyncSession, organization: Organization, plan_id: str) -> dict[str, str]:
    if plan_id not in PLAN_CATALOG or plan_id in {"development", "free"}:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Choose a paid plan")
    settings = get_settings()
    if not organization.stripe_customer_id:
        organization.stripe_customer_id = f"dev_cus_{organization.id[:8]}"
        await session.flush()

    price_id = _stripe_price_id(plan_id)
    if settings.stripe_secret_key and price_id:
        stripe = _load_stripe()
        if stripe:
            stripe.api_key = settings.stripe_secret_key
            checkout = stripe.checkout.Session.create(
                mode="subscription",
                customer=organization.stripe_customer_id,
                line_items=[{"price": price_id, "quantity": 1}],
                success_url=settings.stripe_success_url,
                cancel_url=settings.stripe_cancel_url,
                metadata={"organization_id": organization.id, "plan": plan_id},
                subscription_data={"metadata": {"organization_id": organization.id, "plan": plan_id}},
            )
            return {"url": checkout.url, "session_id": checkout.id, "provider": "stripe"}

    session_id = f"dev_checkout_{uuid4().hex[:16]}"
    return {
        "url": f"{settings.stripe_success_url}&plan={plan_id}&session_id={session_id}",
        "session_id": session_id,
        "provider": "development",
    }


async def create_portal_session(organization: Organization) -> dict[str, str]:
    settings = get_settings()
    if settings.stripe_secret_key and organization.stripe_customer_id:
        stripe = _load_stripe()
        if stripe:
            stripe.api_key = settings.stripe_secret_key
            portal = stripe.billing_portal.Session.create(
                customer=organization.stripe_customer_id,
                return_url=settings.stripe_portal_return_url,
            )
            return {"url": portal.url, "provider": "stripe"}

    return {
        "url": f"{settings.stripe_portal_return_url}&customer={organization.stripe_customer_id or 'development'}",
        "provider": "development",
    }


async def apply_billing_event(session: AsyncSession, event: dict[str, Any]) -> dict[str, str]:
    event_type = str(event.get("type", ""))
    data_object = event.get("data", {}).get("object", {}) if isinstance(event.get("data"), dict) else {}
    metadata = data_object.get("metadata") or {}
    organization_id = metadata.get("organization_id")
    customer_id = data_object.get("customer")
    subscription_id = data_object.get("subscription") or data_object.get("id")

    organization = None
    if organization_id:
        organization = await session.scalar(select(Organization).where(Organization.id == organization_id))
    if not organization and customer_id:
        organization = await session.scalar(select(Organization).where(Organization.stripe_customer_id == customer_id))
    if not organization:
        return {"status": "ignored", "reason": "organization_not_found"}

    if customer_id:
        organization.stripe_customer_id = customer_id
    if subscription_id:
        organization.stripe_subscription_id = subscription_id

    if event_type == "checkout.session.completed":
        plan = metadata.get("plan")
        if plan in PLAN_CATALOG:
            organization.plan = plan
        organization.billing_status = "active"
    elif event_type in {"customer.subscription.created", "customer.subscription.updated"}:
        plan = metadata.get("plan")
        if plan in PLAN_CATALOG:
            organization.plan = plan
        organization.billing_status = str(data_object.get("status") or "active")
    elif event_type == "customer.subscription.deleted":
        organization.billing_status = "canceled"
        organization.plan = "free"

    await session.commit()
    return {"status": "processed", "organization_id": organization.id}


async def active_api_key_count(session: AsyncSession, organization_id: str) -> int:
    return int(
        await session.scalar(
            select(func.count(ApiKey.id)).where(
                ApiKey.organization_id == organization_id,
                ApiKey.enabled.is_(True),
                ApiKey.revoked_at.is_(None),
            )
        )
        or 0
    )


async def provider_credential_count(session: AsyncSession, organization_id: str) -> int:
    return int(
        await session.scalar(
            select(func.count(ProviderCredential.id)).where(ProviderCredential.organization_id == organization_id)
        )
        or 0
    )


async def _usage_for_period(
    session: AsyncSession,
    *,
    organization_id: str,
    period_start: datetime,
    period_end: datetime,
) -> tuple[int, Decimal, Decimal]:
    row = (
        await session.execute(
            select(
                func.count(LlmRequest.id),
                func.coalesce(func.sum(LlmRequest.estimated_cost_usd), 0),
                func.coalesce(func.sum(LlmRequest.billable_cost_usd), 0),
            ).where(
                LlmRequest.organization_id == organization_id,
                LlmRequest.created_at >= period_start,
                LlmRequest.created_at < period_end,
            )
        )
    ).one()
    return int(row[0] or 0), Decimal(str(row[1] or 0)), Decimal(str(row[2] or 0))


def _plan_response(plan: Plan) -> dict[str, Any]:
    data = asdict(plan)
    data["monthly_cost_limit_usd"] = money(plan.monthly_cost_limit_usd) if plan.monthly_cost_limit_usd is not None else None
    return data


def _ratio(value: int | Decimal, limit: int | Decimal | None) -> float:
    if limit in (None, 0):
        return 0
    return min(1, round(float(value) / float(limit), 4))


def _stripe_price_id(plan_id: str) -> str | None:
    settings = get_settings()
    return {
        "pro": settings.stripe_price_pro,
        "team": settings.stripe_price_team,
        "enterprise": settings.stripe_price_enterprise,
    }.get(plan_id)


def _load_stripe():
    try:
        import stripe  # type: ignore
    except ImportError:
        return None
    return stripe

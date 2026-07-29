import json
import hashlib
import hmac
import time

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AuditLog, Organization, User
from app.config import get_settings
from app.db.session import get_db_session
from app.saas_auth import get_current_user, require_org_membership
from app.saas_schemas import BillingCheckoutRequest, BillingCheckoutResponse, BillingPortalResponse
from app.services.billing import (
    apply_billing_event,
    billing_summary_for_org,
    create_checkout_session,
    create_portal_session,
)

router = APIRouter()


@router.get("/orgs/{organization_id}/billing/summary")
async def get_billing_summary(
    organization_id: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, object]:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin", "developer", "viewer"),
    )
    organization = await _get_organization(session, organization_id)
    return await billing_summary_for_org(session, organization)


@router.post("/orgs/{organization_id}/billing/checkout", response_model=BillingCheckoutResponse)
async def create_billing_checkout(
    organization_id: str,
    payload: BillingCheckoutRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> BillingCheckoutResponse:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner",),
    )
    organization = await _get_organization(session, organization_id)
    checkout = await create_checkout_session(session, organization, payload.plan)
    session.add(
        AuditLog(
            organization_id=organization.id,
            user_id=user.id,
            action="billing.checkout_started",
            resource_type="billing",
            resource_id=checkout["session_id"],
            metadata_json=json.dumps({"plan": payload.plan, "provider": checkout["provider"]}, separators=(",", ":")),
        )
    )
    await session.commit()
    return BillingCheckoutResponse(**checkout)


@router.post("/orgs/{organization_id}/billing/portal", response_model=BillingPortalResponse)
async def create_billing_portal(
    organization_id: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> BillingPortalResponse:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner",),
    )
    organization = await _get_organization(session, organization_id)
    portal = await create_portal_session(organization)
    session.add(
        AuditLog(
            organization_id=organization.id,
            user_id=user.id,
            action="billing.portal_opened",
            resource_type="billing",
            metadata_json=json.dumps({"provider": portal["provider"]}, separators=(",", ":")),
        )
    )
    await session.commit()
    return BillingPortalResponse(**portal)


@router.post("/billing/webhook")
async def billing_webhook(
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    raw_body = await request.body()
    _verify_stripe_signature(raw_body, request.headers.get("stripe-signature", ""))
    try:
        event = json.loads(raw_body)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid webhook payload") from exc
    return await apply_billing_event(session, event)


def _verify_stripe_signature(payload: bytes, signature_header: str) -> None:
    secret = get_settings().stripe_webhook_secret
    if not secret:
        if get_settings().is_production:
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Webhook is not configured")
        return
    parts = dict(
        item.split("=", 1)
        for item in signature_header.split(",")
        if "=" in item
    )
    timestamp = parts.get("t", "")
    signature = parts.get("v1", "")
    try:
        if abs(time.time() - int(timestamp)) > 300:
            raise ValueError
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid webhook signature") from exc
    expected = hmac.new(
        secret.encode("utf-8"),
        timestamp.encode("ascii") + b"." + payload,
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid webhook signature")


async def _get_organization(session: AsyncSession, organization_id: str) -> Organization:
    organization = await session.scalar(select(Organization).where(Organization.id == organization_id))
    if not organization:
        raise RuntimeError("Organization membership exists but organization row is missing")
    return organization

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AlertEvent, AlertPolicy, User
from app.db.session import get_db_session
from app.saas_auth import get_current_user, require_org_membership
from app.saas_schemas import AlertEventResponse, AlertPolicyResponse, AlertPolicyUpsertRequest
from app.services.alerts import alert_event_response, alert_policy_response, evaluate_alert_policies
from app.services.url_security import validate_outbound_url

router = APIRouter()


@router.get("/orgs/{organization_id}/alert-policies")
async def list_alert_policies(
    organization_id: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, list[AlertPolicyResponse]]:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin", "developer", "viewer"),
    )
    policies = (
        await session.scalars(
            select(AlertPolicy)
            .where(AlertPolicy.organization_id == organization_id)
            .order_by(AlertPolicy.created_at.desc())
        )
    ).all()
    return {"data": [AlertPolicyResponse(**alert_policy_response(policy)) for policy in policies]}


@router.post("/orgs/{organization_id}/alert-policies", status_code=status.HTTP_201_CREATED)
async def create_alert_policy(
    organization_id: str,
    payload: AlertPolicyUpsertRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, AlertPolicyResponse]:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin", "developer"),
    )
    target = await _validated_target(payload.channel, payload.target)
    policy = AlertPolicy(
        organization_id=organization_id,
        name=payload.name.strip(),
        metric=payload.metric,
        threshold=Decimal(str(payload.threshold)),
        window_minutes=payload.window_minutes,
        channel=payload.channel,
        target=target,
        enabled=payload.enabled,
    )
    session.add(policy)
    await session.commit()
    return {"data": AlertPolicyResponse(**alert_policy_response(policy))}


@router.put("/orgs/{organization_id}/alert-policies/{policy_id}")
async def update_alert_policy(
    organization_id: str,
    policy_id: str,
    payload: AlertPolicyUpsertRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, AlertPolicyResponse]:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin", "developer"),
    )
    policy = await session.scalar(
        select(AlertPolicy).where(AlertPolicy.organization_id == organization_id, AlertPolicy.id == policy_id)
    )
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert policy not found")
    policy.name = payload.name.strip()
    policy.metric = payload.metric
    policy.threshold = Decimal(str(payload.threshold))
    policy.window_minutes = payload.window_minutes
    policy.channel = payload.channel
    policy.target = await _validated_target(payload.channel, payload.target)
    policy.enabled = payload.enabled
    await session.commit()
    return {"data": AlertPolicyResponse(**alert_policy_response(policy))}


@router.post("/orgs/{organization_id}/alerts/evaluate")
async def evaluate_alerts(
    organization_id: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, list[AlertEventResponse]]:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin", "developer"),
    )
    events = await evaluate_alert_policies(session, organization_id=organization_id)
    return {"data": [AlertEventResponse(**alert_event_response(event)) for event in events]}


async def _validated_target(channel: str, target: str | None) -> str | None:
    if channel not in {"webhook", "slack"} or not target:
        return target
    try:
        return await validate_outbound_url(target, label="Alert webhook URL")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc


@router.get("/orgs/{organization_id}/alert-events")
async def list_alert_events(
    organization_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, list[AlertEventResponse]]:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin", "developer", "viewer"),
    )
    events = (
        await session.scalars(
            select(AlertEvent)
            .where(AlertEvent.organization_id == organization_id)
            .order_by(AlertEvent.created_at.desc())
            .limit(limit)
        )
    ).all()
    return {"data": [AlertEventResponse(**alert_event_response(event)) for event in events]}

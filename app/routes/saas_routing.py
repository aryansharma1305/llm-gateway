from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ModelAlias, ModelFallback, User
from app.db.session import get_db_session
from app.saas_auth import get_current_user, require_org_membership
from app.saas_schemas import ModelAliasResponse, ModelAliasUpsertRequest
from app.services.advanced_routing import model_alias_response, upsert_model_alias

router = APIRouter()


@router.get("/orgs/{organization_id}/routing/model-aliases")
async def list_model_aliases(
    organization_id: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, list[ModelAliasResponse]]:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin", "developer", "viewer"),
    )
    aliases = (
        await session.scalars(
            select(ModelAlias)
            .where(ModelAlias.organization_id == organization_id)
            .order_by(ModelAlias.alias)
        )
    ).all()
    data = []
    for alias in aliases:
        fallbacks = (
            await session.scalars(
                select(ModelFallback)
                .where(ModelFallback.model_alias_id == alias.id)
                .order_by(ModelFallback.priority)
            )
        ).all()
        data.append(ModelAliasResponse(**model_alias_response(alias, list(fallbacks))))
    return {"data": data}


@router.put("/orgs/{organization_id}/routing/model-aliases/{alias}")
async def put_model_alias(
    organization_id: str,
    alias: str,
    payload: ModelAliasUpsertRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, ModelAliasResponse]:
    await require_org_membership(
        organization_id=organization_id,
        user=user,
        session=session,
        allowed_roles=("owner", "admin", "developer"),
    )
    if payload.alias != alias:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Alias path/body mismatch")
    model_alias = await upsert_model_alias(session, organization_id=organization_id, payload=payload)
    fallbacks = (
        await session.scalars(
            select(ModelFallback)
            .where(ModelFallback.model_alias_id == model_alias.id)
            .order_by(ModelFallback.priority)
        )
    ).all()
    return {"data": ModelAliasResponse(**model_alias_response(model_alias, list(fallbacks)))}

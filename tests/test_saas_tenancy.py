from sqlalchemy import select

from app.db.models import ApiKey, LlmRequest, ModelAlias, Organization, OrganizationMember, User
from app.db.session import AsyncSessionLocal


async def test_bootstrap_creates_development_tenant(client):
    async with AsyncSessionLocal() as session:
        organization = await session.scalar(select(Organization).where(Organization.slug == "development"))
        user = await session.scalar(select(User).where(User.email == "owner@example.com"))
        membership = await session.scalar(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == organization.id,
                OrganizationMember.user_id == user.id,
            )
        )
        api_key = await session.scalar(select(ApiKey).where(ApiKey.organization_id == organization.id))
        model_alias = await session.scalar(
            select(ModelAlias).where(
                ModelAlias.organization_id == organization.id,
                ModelAlias.alias == "fake-fast",
            )
        )

    assert organization is not None
    assert user is not None
    assert membership is not None
    assert membership.role == "owner"
    assert api_key is not None
    assert model_alias is not None


async def test_gateway_request_logs_are_organization_scoped(client):
    response = await client.post(
        "/v1/chat/completions",
        headers={"Authorization": "Bearer test-key", "X-Cache-Mode": "bypass"},
        json={
            "model": "fake-fast",
            "messages": [{"role": "user", "content": "tenant scoped log"}],
        },
    )

    assert response.status_code == 200

    async with AsyncSessionLocal() as session:
        organization = await session.scalar(select(Organization).where(Organization.slug == "development"))
        request_log = await session.scalar(
            select(LlmRequest)
            .where(
                LlmRequest.organization_id == organization.id,
                LlmRequest.model_alias == "fake-fast",
            )
            .order_by(LlmRequest.created_at.desc())
        )

    assert request_log is not None
    assert request_log.organization_id == organization.id
    assert request_log.request_id is not None

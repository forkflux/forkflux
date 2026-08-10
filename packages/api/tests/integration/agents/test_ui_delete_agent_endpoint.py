from forkflux_api.agents.models import AgentApiToken, AgentIdentity
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from tests.factories import AgentApiTokenFactory, AgentIdentityFactory


async def test_delete_agent_returns_204_and_soft_deletes_agent_and_revokes_token(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    agent = await AgentIdentityFactory.create(db_session, agent_label="agent-1")
    token = await AgentApiTokenFactory.create(db_session, agent_id=agent.id, is_active=True)

    response = await client.delete(f"/api/v1/ui/agents/{agent.id}")

    assert response.status_code == 204
    assert response.content == b""

    await db_session.refresh(agent)
    assert agent.is_deleted is True

    await db_session.refresh(token)
    assert token.is_active is False
    assert token.revoked_at is not None


async def test_delete_agent_returns_422_when_agent_not_found(
    client: AsyncClient,
) -> None:
    response = await client.delete("/api/v1/ui/agents/999_999")

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail[0]["loc"] == ["path", "agent_id"]
    assert detail[0]["type"] == "agent_identity.not_found"
    assert detail[0]["input"] == 999_999


async def test_delete_agent_returns_422_for_soft_deleted_agent(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    soft_deleted_agent = await AgentIdentityFactory.create(
        db_session,
        agent_label="ghost",
        is_deleted=True,
    )

    response = await client.delete(f"/api/v1/ui/agents/{soft_deleted_agent.id}")

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail[0]["loc"] == ["path", "agent_id"]
    assert detail[0]["type"] == "agent_identity.not_found"


async def test_delete_agent_revokes_all_active_tokens(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    agent = await AgentIdentityFactory.create(db_session, agent_label="agent-2")
    token_1 = await AgentApiTokenFactory.create(db_session, agent_id=agent.id, is_active=True)
    token_2 = await AgentApiTokenFactory.create(db_session, agent_id=agent.id, is_active=True)

    response = await client.delete(f"/api/v1/ui/agents/{agent.id}")

    assert response.status_code == 204

    tokens = (
        (
            await db_session.execute(
                select(AgentApiToken)
                .where(AgentApiToken.agent_id == agent.id)
                .execution_options(populate_existing=True)
            )
        )
        .scalars()
        .all()
    )
    assert len(tokens) == 2
    assert all(t.is_active is False for t in tokens)
    assert all(t.revoked_at is not None for t in tokens)
    assert token_1.id in {t.id for t in tokens}
    assert token_2.id in {t.id for t in tokens}


async def test_delete_agent_does_not_revoke_tokens_when_agent_missing(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    agent = await AgentIdentityFactory.create(db_session, agent_label="agent-3")
    token = await AgentApiTokenFactory.create(
        db_session,
        agent_id=agent.id,
        is_active=True,
        revoked_at=None,
    )

    response = await client.delete("/api/v1/ui/agents/999_999")

    assert response.status_code == 422

    await db_session.refresh(token)
    assert token.is_active is True
    assert token.revoked_at is None

    remaining_agent = (
        await db_session.execute(
            select(AgentIdentity).where(AgentIdentity.id == agent.id).execution_options(populate_existing=True)
        )
    ).scalar_one()
    assert remaining_agent.is_deleted is False

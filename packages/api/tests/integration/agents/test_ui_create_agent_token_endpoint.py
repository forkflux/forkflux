import hashlib

from forkflux_api.agents.models import AgentApiToken
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from tests.factories import AgentIdentityFactory


async def test_create_agent_token_returns_201_and_persists_token(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    agent = await AgentIdentityFactory.create(db_session, agent_label="backend-agent")

    response = await client.post(f"/api/v1/ui/agents/{agent.id}/tokens")

    assert response.status_code == 201
    body = response.json()
    assert body["agent_id"] == agent.id
    assert body["api_token"]

    token_hash = hashlib.sha256(body["api_token"].encode()).hexdigest()
    token = (await db_session.execute(select(AgentApiToken).where(AgentApiToken.token_hash == token_hash))).scalar_one()
    assert token.agent_id == agent.id
    assert token.is_active is True


async def test_create_agent_token_returns_422_when_agent_does_not_exist(
    client: AsyncClient,
) -> None:
    response = await client.post("/api/v1/ui/agents/999_999/tokens")

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail[0]["loc"] == ["path", "agent_id"]
    assert detail[0]["type"] == "agent_identity.not_found"
    assert detail[0]["input"] == 999_999


async def test_create_agent_token_returns_422_when_agent_is_soft_deleted(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    soft_deleted_agent = await AgentIdentityFactory.create(
        db_session,
        agent_label="ghost-agent",
        is_deleted=True,
    )

    response = await client.post(f"/api/v1/ui/agents/{soft_deleted_agent.id}/tokens")

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail[0]["loc"] == ["path", "agent_id"]
    assert detail[0]["type"] == "agent_identity.not_found"
    assert detail[0]["input"] == soft_deleted_agent.id

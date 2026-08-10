from forkflux_api.agents.models import AgentIdentity, AgentIdentityRole
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from tests.factories import AgentIdentityFactory, AgentIdentityRoleFactory, TargetRoleFactory


async def test_update_agent_returns_200_and_updates_label_and_roles(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    backend_role = await TargetRoleFactory.create(db_session, role_key="backend", role_label="Backend")
    frontend_role = await TargetRoleFactory.create(db_session, role_key="frontend", role_label="Frontend")
    devops_role = await TargetRoleFactory.create(db_session, role_key="devops", role_label="DevOps")

    agent = await AgentIdentityFactory.create(db_session, agent_label="old-label")
    await AgentIdentityRoleFactory.create(
        db_session,
        agent_identity_id=agent.id,
        target_role_id=backend_role.id,
        agent_identity=agent,
        target_role=backend_role,
    )
    await AgentIdentityRoleFactory.create(
        db_session,
        agent_identity_id=agent.id,
        target_role_id=frontend_role.id,
        agent_identity=agent,
        target_role=frontend_role,
    )

    payload = {
        "agent_label": "new-label",
        "target_role_ids": [frontend_role.id, devops_role.id],
    }

    response = await client.patch(f"/api/v1/ui/agents/{agent.id}", json=payload)

    assert response.status_code == 200
    body = response.json()
    assert body["agent_id"] == agent.id
    assert body["agent_label"] == "new-label"
    assert body["target_role_ids"] == [frontend_role.id, devops_role.id]

    updated_agent = (
        await db_session.execute(
            select(AgentIdentity).where(AgentIdentity.id == agent.id).execution_options(populate_existing=True)
        )
    ).scalar_one()
    assert updated_agent.agent_label == "new-label"

    assignments = (
        (
            await db_session.execute(
                select(AgentIdentityRole)
                .where(AgentIdentityRole.agent_identity_id == agent.id)
                .order_by(AgentIdentityRole.target_role_id.asc())
            )
        )
        .scalars()
        .all()
    )
    assert len(assignments) == 2
    assert {a.target_role_id for a in assignments} == {frontend_role.id, devops_role.id}


async def test_update_agent_returns_200_when_only_label_changes_and_roles_preserved(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    backend_role = await TargetRoleFactory.create(db_session, role_key="backend", role_label="Backend")
    frontend_role = await TargetRoleFactory.create(db_session, role_key="frontend", role_label="Frontend")

    agent = await AgentIdentityFactory.create(db_session, agent_label="old-label")
    await AgentIdentityRoleFactory.create(
        db_session,
        agent_identity_id=agent.id,
        target_role_id=backend_role.id,
        agent_identity=agent,
        target_role=backend_role,
    )
    await AgentIdentityRoleFactory.create(
        db_session,
        agent_identity_id=agent.id,
        target_role_id=frontend_role.id,
        agent_identity=agent,
        target_role=frontend_role,
    )

    payload = {"agent_label": "new-label"}

    response = await client.patch(f"/api/v1/ui/agents/{agent.id}", json=payload)

    assert response.status_code == 200
    body = response.json()
    assert body["agent_id"] == agent.id
    assert body["agent_label"] == "new-label"
    assert set(body["target_role_ids"]) == {backend_role.id, frontend_role.id}

    assignments = (
        (
            await db_session.execute(
                select(AgentIdentityRole)
                .where(AgentIdentityRole.agent_identity_id == agent.id)
                .order_by(AgentIdentityRole.target_role_id.asc())
            )
        )
        .scalars()
        .all()
    )
    assert len(assignments) == 2
    assert {a.target_role_id for a in assignments} == {backend_role.id, frontend_role.id}


async def test_update_agent_returns_200_when_only_roles_change(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    backend_role = await TargetRoleFactory.create(db_session, role_key="backend", role_label="Backend")
    frontend_role = await TargetRoleFactory.create(db_session, role_key="frontend", role_label="Frontend")
    devops_role = await TargetRoleFactory.create(db_session, role_key="devops", role_label="DevOps")

    agent = await AgentIdentityFactory.create(db_session, agent_label="unchanged-label")
    await AgentIdentityRoleFactory.create(
        db_session,
        agent_identity_id=agent.id,
        target_role_id=backend_role.id,
        agent_identity=agent,
        target_role=backend_role,
    )

    payload = {
        "agent_label": "unchanged-label",
        "target_role_ids": [frontend_role.id, devops_role.id],
    }

    response = await client.patch(f"/api/v1/ui/agents/{agent.id}", json=payload)

    assert response.status_code == 200
    body = response.json()
    assert body["agent_label"] == "unchanged-label"
    assert body["target_role_ids"] == [frontend_role.id, devops_role.id]


async def test_update_agent_returns_422_when_agent_not_found(
    client: AsyncClient,
) -> None:
    payload = {"agent_label": "new-label", "target_role_ids": [1]}

    response = await client.patch("/api/v1/ui/agents/999_999", json=payload)

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail[0]["loc"] == ["path", "agent_id"]
    assert detail[0]["type"] == "agent_identity.not_found"
    assert detail[0]["input"] == 999_999


async def test_update_agent_returns_422_when_role_ids_do_not_exist(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    backend_role = await TargetRoleFactory.create(db_session, role_key="backend", role_label="Backend")
    agent = await AgentIdentityFactory.create(db_session, agent_label="old-label")
    await AgentIdentityRoleFactory.create(
        db_session,
        agent_identity_id=agent.id,
        target_role_id=backend_role.id,
        agent_identity=agent,
        target_role=backend_role,
    )

    payload = {"agent_label": "new-label", "target_role_ids": [backend_role.id, 999_999]}

    response = await client.patch(f"/api/v1/ui/agents/{agent.id}", json=payload)

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail[0]["loc"] == ["body", "target_role_ids"]
    assert detail[0]["type"] == "target_role.not_found"
    assert detail[0]["input"] == [backend_role.id, 999_999]


async def test_update_agent_returns_422_when_required_fields_missing(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    agent = await AgentIdentityFactory.create(db_session, agent_label="old-label")

    response = await client.patch(f"/api/v1/ui/agents/{agent.id}", json={})

    assert response.status_code == 422
    locs = {tuple(item["loc"]) for item in response.json()["detail"]}
    assert ("body", "agent_label") in locs


async def test_update_agent_returns_422_when_agent_label_empty(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    agent = await AgentIdentityFactory.create(db_session, agent_label="old-label")

    payload = {"agent_label": "", "target_role_ids": [1]}

    response = await client.patch(f"/api/v1/ui/agents/{agent.id}", json=payload)

    assert response.status_code == 422
    locs = {tuple(item["loc"]) for item in response.json()["detail"]}
    assert ("body", "agent_label") in locs


async def test_update_agent_returns_422_when_target_role_ids_empty(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    agent = await AgentIdentityFactory.create(db_session, agent_label="old-label")

    payload = {"agent_label": "new-label", "target_role_ids": []}

    response = await client.patch(f"/api/v1/ui/agents/{agent.id}", json=payload)

    assert response.status_code == 422
    locs = {tuple(item["loc"]) for item in response.json()["detail"]}
    assert ("body", "target_role_ids") in locs


async def test_update_agent_returns_422_when_role_is_soft_deleted(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    soft_deleted_role = await TargetRoleFactory.create(
        db_session,
        role_key="ghost",
        role_label="Ghost",
        is_deleted=True,
    )
    agent = await AgentIdentityFactory.create(db_session, agent_label="old-label")

    payload = {"agent_label": "new-label", "target_role_ids": [soft_deleted_role.id]}

    response = await client.patch(f"/api/v1/ui/agents/{agent.id}", json=payload)

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail[0]["loc"] == ["body", "target_role_ids"]
    assert detail[0]["type"] == "target_role.not_found"
    assert detail[0]["input"] == [soft_deleted_role.id]

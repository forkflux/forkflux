import pytest
from forkflux_api.agents.dto import AgentIdentityCreate, AgentIdentityRoleAssign
from forkflux_api.agents.exceptions import (
    AgentIdentityConflictError,
    AgentIdentityNotFoundError,
    AgentIdentityRoleConflictError,
    AgentIdentityRoleNotFoundError,
)
from forkflux_api.agents.models import AgentIdentity, AgentIdentityRole
from forkflux_api.agents.repositories import AgentIdentityRepository, AgentIdentityRoleRepository
from sqlalchemy.ext.asyncio import AsyncSession
from tests.factories import AgentIdentityFactory, AgentIdentityRoleFactory, TargetRoleFactory


async def test_agent_identity_repository_init_sets_session_and_logger(db_session: AsyncSession) -> None:
    repository = AgentIdentityRepository(session=db_session, trace_id="trace-123")

    assert repository._session is db_session
    assert repository._logger is not None


async def test_agent_identity_repository_get_by_id_returns_identity(db_session: AsyncSession) -> None:
    identity = await AgentIdentityFactory.create(
        db_session,
        agent_label="agent-identity-1",
    )

    repository = AgentIdentityRepository(session=db_session, trace_id="trace-123")

    result = await repository.get_by_id(agent_identity_id=identity.id)

    assert isinstance(result, AgentIdentity)
    assert result.id == identity.id
    assert result.agent_label == "agent-identity-1"


async def test_agent_identity_repository_list_returns_identities(db_session: AsyncSession) -> None:
    first_identity = await AgentIdentityFactory.create(
        db_session,
        agent_label="agent-list-1",
    )
    second_identity = await AgentIdentityFactory.create(
        db_session,
        agent_label="agent-list-2",
    )

    repository = AgentIdentityRepository(session=db_session, trace_id="trace-123")

    identities = await repository.list()

    identity_ids = {identity.id for identity in identities}

    assert first_identity.id in identity_ids
    assert second_identity.id in identity_ids


async def test_agent_identity_repository_list_excludes_deleted_identities(db_session: AsyncSession) -> None:
    active_identity = await AgentIdentityFactory.create(
        db_session,
        agent_label="agent-list-active",
    )
    deleted_identity = await AgentIdentityFactory.create(
        db_session,
        agent_label="agent-list-deleted",
        is_deleted=True,
    )

    repository = AgentIdentityRepository(session=db_session, trace_id="trace-123")

    identities = await repository.list()

    identity_ids = {identity.id for identity in identities}

    assert active_identity.id in identity_ids
    assert deleted_identity.id not in identity_ids


async def test_agent_identity_repository_get_by_id_raises_not_found(db_session: AsyncSession) -> None:
    repository = AgentIdentityRepository(session=db_session, trace_id="trace-123")

    with pytest.raises(AgentIdentityNotFoundError):
        await repository.get_by_id(agent_identity_id=999_999)


async def test_agent_identity_repository_get_by_id_raises_not_found_for_deleted_identity(
    db_session: AsyncSession,
) -> None:
    deleted_identity = await AgentIdentityFactory.create(
        db_session,
        agent_label="agent-get-deleted",
        is_deleted=True,
    )

    repository = AgentIdentityRepository(session=db_session, trace_id="trace-123")

    with pytest.raises(AgentIdentityNotFoundError):
        await repository.get_by_id(agent_identity_id=deleted_identity.id)


async def test_agent_identity_repository_create_persists_and_returns_identity(db_session: AsyncSession) -> None:
    repository = AgentIdentityRepository(session=db_session, trace_id="trace-123")
    dto = AgentIdentityCreate(
        agent_label="agent-create-1",
    )

    created_identity = await repository.create(dto=dto)

    fetched_identity = await db_session.get(AgentIdentity, created_identity.id)

    assert isinstance(created_identity, AgentIdentity)
    assert created_identity.id is not None
    assert created_identity.agent_label == "agent-create-1"
    assert created_identity.is_deleted is False
    assert created_identity.created_at is not None
    assert fetched_identity is not None
    assert fetched_identity.agent_label == "agent-create-1"
    assert fetched_identity.is_deleted is False


async def test_agent_identity_repository_create_raises_conflict_on_integrity_error(db_session: AsyncSession) -> None:
    repository = AgentIdentityRepository(session=db_session, trace_id="trace-123")
    dto = AgentIdentityCreate(
        agent_label=None,
    )

    with pytest.raises(AgentIdentityConflictError):
        await repository.create(dto=dto)


async def test_agent_identity_repository_update_label_updates_label(db_session: AsyncSession) -> None:
    identity = await AgentIdentityFactory.create(
        db_session,
        agent_label="agent-update-label-1",
    )
    repository = AgentIdentityRepository(session=db_session, trace_id="trace-123")

    updated_identity = await repository.update_label(agent_identity_id=identity.id, agent_label="renamed-agent")

    assert updated_identity.id == identity.id
    assert updated_identity.agent_label == "renamed-agent"


async def test_agent_identity_repository_update_label_raises_not_found_for_deleted_identity(
    db_session: AsyncSession,
) -> None:
    deleted_identity = await AgentIdentityFactory.create(
        db_session,
        agent_label="agent-update-label-deleted",
        is_deleted=True,
    )
    repository = AgentIdentityRepository(session=db_session, trace_id="trace-123")

    with pytest.raises(AgentIdentityNotFoundError):
        await repository.update_label(agent_identity_id=deleted_identity.id, agent_label="should-not-update")


async def test_agent_identity_repository_delete_soft_deletes_identity(db_session: AsyncSession) -> None:
    identity = await AgentIdentityFactory.create(
        db_session,
        agent_label="agent-delete-1",
    )
    repository = AgentIdentityRepository(session=db_session, trace_id="trace-123")

    await repository.delete(agent_identity_id=identity.id)

    fetched_identity = await db_session.get(AgentIdentity, identity.id)

    assert fetched_identity is not None
    assert fetched_identity.is_deleted is True


async def test_agent_identity_repository_delete_raises_not_found_for_missing_identity(db_session: AsyncSession) -> None:
    repository = AgentIdentityRepository(session=db_session, trace_id="trace-123")

    with pytest.raises(AgentIdentityNotFoundError):
        await repository.delete(agent_identity_id=999_999)


async def test_agent_identity_repository_delete_raises_not_found_for_deleted_identity(
    db_session: AsyncSession,
) -> None:
    deleted_identity = await AgentIdentityFactory.create(
        db_session,
        agent_label="agent-delete-deleted",
        is_deleted=True,
    )
    repository = AgentIdentityRepository(session=db_session, trace_id="trace-123")

    with pytest.raises(AgentIdentityNotFoundError):
        await repository.delete(agent_identity_id=deleted_identity.id)


async def test_agent_identity_role_repository_assign_persists_and_returns_assignment(db_session: AsyncSession) -> None:
    role = await TargetRoleFactory.create(
        db_session,
        role_key="agent-role-assign-role",
        role_label="Agent role assign role",
    )
    identity = await AgentIdentityFactory.create(
        db_session,
        agent_label="agent-role-assign-identity",
    )
    repository = AgentIdentityRoleRepository(session=db_session, trace_id="trace-123")
    dto = AgentIdentityRoleAssign(agent_identity_id=identity.id, target_role_id=role.id)

    assignment = await repository.assign(dto=dto)

    fetched_assignment = await db_session.get(AgentIdentityRole, assignment.id)

    assert assignment.id is not None
    assert assignment.agent_identity_id == identity.id
    assert assignment.target_role_id == role.id
    assert assignment.created_at is not None
    assert fetched_assignment is not None
    assert fetched_assignment.agent_identity_id == identity.id
    assert fetched_assignment.target_role_id == role.id


async def test_agent_identity_role_repository_assign_raises_conflict_for_duplicate_pair(
    db_session: AsyncSession,
) -> None:
    role = await TargetRoleFactory.create(
        db_session,
        role_key="agent-role-assign-duplicate-role",
        role_label="Agent role assign duplicate role",
    )
    identity = await AgentIdentityFactory.create(
        db_session,
        agent_label="agent-role-assign-duplicate-identity",
    )
    repository = AgentIdentityRoleRepository(session=db_session, trace_id="trace-123")
    dto = AgentIdentityRoleAssign(agent_identity_id=identity.id, target_role_id=role.id)

    await repository.assign(dto=dto)

    with pytest.raises(AgentIdentityRoleConflictError):
        await repository.assign(dto=dto)


async def test_agent_identity_role_repository_list_role_ids_for_agent_returns_sorted_ids(
    db_session: AsyncSession,
) -> None:
    first_role = await TargetRoleFactory.create(
        db_session,
        role_key="agent-role-list-first-role",
        role_label="Agent role list first role",
    )
    second_role = await TargetRoleFactory.create(
        db_session,
        role_key="agent-role-list-second-role",
        role_label="Agent role list second role",
    )
    identity = await AgentIdentityFactory.create(
        db_session,
        agent_label="agent-role-list-identity",
    )
    repository = AgentIdentityRoleRepository(session=db_session, trace_id="trace-123")

    await repository.assign(dto=AgentIdentityRoleAssign(agent_identity_id=identity.id, target_role_id=second_role.id))
    await repository.assign(dto=AgentIdentityRoleAssign(agent_identity_id=identity.id, target_role_id=first_role.id))

    role_ids = await repository.list_role_ids_for_agent(agent_identity_id=identity.id)

    assert role_ids == sorted([first_role.id, second_role.id])


async def test_agent_identity_role_repository_remove_deletes_assignment(db_session: AsyncSession) -> None:
    role = await TargetRoleFactory.create(
        db_session,
        role_key="agent-role-remove-role",
        role_label="Agent role remove role",
    )
    identity = await AgentIdentityFactory.create(
        db_session,
        agent_label="agent-role-remove-identity",
    )
    repository = AgentIdentityRoleRepository(session=db_session, trace_id="trace-123")
    assignment = await repository.assign(
        dto=AgentIdentityRoleAssign(agent_identity_id=identity.id, target_role_id=role.id)
    )

    await repository.remove(agent_identity_id=identity.id, target_role_id=role.id)

    deleted = await db_session.get(AgentIdentityRole, assignment.id)

    assert deleted is None


async def test_agent_identity_role_repository_remove_raises_not_found_for_missing_pair(
    db_session: AsyncSession,
) -> None:
    repository = AgentIdentityRoleRepository(session=db_session, trace_id="trace-123")

    with pytest.raises(AgentIdentityRoleNotFoundError):
        await repository.remove(agent_identity_id=999_999, target_role_id=999_998)


async def test_agent_identity_repository_list_with_roles_returns_agents_with_eagerly_loaded_roles(
    db_session: AsyncSession,
) -> None:
    backend_role = await TargetRoleFactory.create(
        db_session,
        role_key="backend",
        role_label="Backend",
    )
    frontend_role = await TargetRoleFactory.create(
        db_session,
        role_key="frontend",
        role_label="Frontend",
    )
    agent_with_roles = await AgentIdentityFactory.create(
        db_session,
        agent_label="agent-with-roles",
    )
    agent_without_roles = await AgentIdentityFactory.create(
        db_session,
        agent_label="agent-without-roles",
    )
    await AgentIdentityRoleFactory.create(
        db_session,
        agent_identity_id=agent_with_roles.id,
        target_role_id=backend_role.id,
        agent_identity=agent_with_roles,
        target_role=backend_role,
    )
    await AgentIdentityRoleFactory.create(
        db_session,
        agent_identity_id=agent_with_roles.id,
        target_role_id=frontend_role.id,
        agent_identity=agent_with_roles,
        target_role=frontend_role,
    )

    repository = AgentIdentityRepository(session=db_session, trace_id="trace-123")
    agents = await repository.list_with_roles()

    by_label = {agent.agent_label: agent for agent in agents}

    agent_with = by_label[agent_with_roles.agent_label]
    assert len(agent_with.role_assignments) == 2
    role_keys = {assignment.target_role.role_key for assignment in agent_with.role_assignments}
    role_labels = {assignment.target_role.role_label for assignment in agent_with.role_assignments}
    assert role_keys == {"backend", "frontend"}
    assert role_labels == {"Backend", "Frontend"}

    agent_without = by_label[agent_without_roles.agent_label]
    assert agent_without.role_assignments == []


async def test_agent_identity_repository_list_with_roles_excludes_deleted_identities(
    db_session: AsyncSession,
) -> None:
    active_identity = await AgentIdentityFactory.create(
        db_session,
        agent_label="agent-with-roles-active",
    )
    deleted_identity = await AgentIdentityFactory.create(
        db_session,
        agent_label="agent-with-roles-deleted",
        is_deleted=True,
    )

    repository = AgentIdentityRepository(session=db_session, trace_id="trace-123")
    agents = await repository.list_with_roles()

    by_label = {agent.agent_label: agent for agent in agents}

    assert active_identity.agent_label in by_label
    assert deleted_identity.agent_label not in by_label


async def test_agent_identity_repository_list_with_roles_excludes_soft_deleted_role_assignments(
    db_session: AsyncSession,
) -> None:
    active_role = await TargetRoleFactory.create(
        db_session,
        role_key="agent-with-roles-active-role",
        role_label="Active role",
    )
    soft_deleted_role = await TargetRoleFactory.create(
        db_session,
        role_key="agent-with-roles-soft-deleted-role",
        role_label="Soft deleted role",
        is_deleted=True,
    )
    agent = await AgentIdentityFactory.create(
        db_session,
        agent_label="agent-with-soft-deleted-role",
    )
    await AgentIdentityRoleFactory.create(
        db_session,
        agent_identity_id=agent.id,
        target_role_id=active_role.id,
        agent_identity=agent,
        target_role=active_role,
    )
    await AgentIdentityRoleFactory.create(
        db_session,
        agent_identity_id=agent.id,
        target_role_id=soft_deleted_role.id,
        agent_identity=agent,
        target_role=soft_deleted_role,
    )

    repository = AgentIdentityRepository(session=db_session, trace_id="trace-123")
    agents = await repository.list_with_roles()

    by_label = {agent.agent_label: agent for agent in agents}
    agent_with = by_label[agent.agent_label]

    assert len(agent_with.role_assignments) == 1
    assert agent_with.role_assignments[0].target_role.role_key == "agent-with-roles-active-role"


async def test_agent_identity_role_repository_list_role_ids_for_agent_returns_empty_for_deleted_agent(
    db_session: AsyncSession,
) -> None:
    role = await TargetRoleFactory.create(
        db_session,
        role_key="agent-role-list-deleted-role",
        role_label="Agent role list deleted role",
    )
    deleted_identity = await AgentIdentityFactory.create(
        db_session,
        agent_label="agent-role-list-deleted-identity",
        is_deleted=True,
    )
    repository = AgentIdentityRoleRepository(session=db_session, trace_id="trace-123")
    await repository.assign(dto=AgentIdentityRoleAssign(agent_identity_id=deleted_identity.id, target_role_id=role.id))

    role_ids = await repository.list_role_ids_for_agent(agent_identity_id=deleted_identity.id)

    assert role_ids == []


async def test_agent_identity_role_repository_list_role_ids_for_agent_excludes_soft_deleted_role(
    db_session: AsyncSession,
) -> None:
    active_role = await TargetRoleFactory.create(
        db_session,
        role_key="agent-role-list-active-role",
        role_label="Agent role list active role",
    )
    soft_deleted_role = await TargetRoleFactory.create(
        db_session,
        role_key="agent-role-list-soft-deleted-role",
        role_label="Agent role list soft deleted role",
        is_deleted=True,
    )
    identity = await AgentIdentityFactory.create(
        db_session,
        agent_label="agent-role-list-soft-deleted-identity",
    )
    repository = AgentIdentityRoleRepository(session=db_session, trace_id="trace-123")
    await repository.assign(dto=AgentIdentityRoleAssign(agent_identity_id=identity.id, target_role_id=active_role.id))
    await repository.assign(
        dto=AgentIdentityRoleAssign(agent_identity_id=identity.id, target_role_id=soft_deleted_role.id)
    )

    role_ids = await repository.list_role_ids_for_agent(agent_identity_id=identity.id)

    assert role_ids == [active_role.id]

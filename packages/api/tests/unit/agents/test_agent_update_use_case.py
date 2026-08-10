from unittest.mock import AsyncMock, Mock

import pytest
from forkflux_api.agents.dto import AgentIdentityRoleAssign, AgentUpdate, AgentUpdateResult
from forkflux_api.agents.exceptions import AgentIdentityNotFoundError, TargetRoleNotFoundError
from forkflux_api.agents.services import AgentUpdateUseCase


def _build_use_case() -> tuple[AgentUpdateUseCase, dict[str, Mock]]:
    target_role_service = Mock()
    target_role_service.get_roles_by_ids = AsyncMock()
    agent_identity_service = Mock()
    agent_identity_service.get_by_id = AsyncMock()
    agent_identity_service.update_label = AsyncMock()
    agent_identity_role_service = Mock()
    agent_identity_role_service.assign_role = AsyncMock()
    agent_identity_role_service.unassign_role = AsyncMock()
    agent_identity_role_service.list_role_ids = AsyncMock()

    use_case = AgentUpdateUseCase(
        target_role_service=target_role_service,
        agent_identity_service=agent_identity_service,
        agent_identity_role_service=agent_identity_role_service,
        trace_id="trace-123",
    )
    return use_case, {
        "target_role_service": target_role_service,
        "agent_identity_service": agent_identity_service,
        "agent_identity_role_service": agent_identity_role_service,
    }


async def test_update_agent_updates_label_and_syncs_roles() -> None:
    use_case, mocks = _build_use_case()
    dto = AgentUpdate(agent_label="new-label", target_role_ids=[1, 2, 3])

    mocks["target_role_service"].get_roles_by_ids.return_value = [Mock(id=1), Mock(id=2), Mock(id=3)]
    mocks["agent_identity_role_service"].list_role_ids.return_value = [1, 4]

    result = await use_case.update_agent(42, dto)

    mocks["agent_identity_service"].get_by_id.assert_awaited_once_with(42)
    mocks["agent_identity_service"].update_label.assert_awaited_once_with(42, "new-label")
    mocks["target_role_service"].get_roles_by_ids.assert_awaited_once_with([1, 2, 3])
    mocks["agent_identity_role_service"].list_role_ids.assert_awaited_once_with(42)

    # roles 2 and 3 are new (desired - current), role 4 is removed (current - desired)
    assert mocks["agent_identity_role_service"].assign_role.await_count == 2
    mocks["agent_identity_role_service"].assign_role.assert_any_await(
        AgentIdentityRoleAssign(agent_identity_id=42, target_role_id=2)
    )
    mocks["agent_identity_role_service"].assign_role.assert_any_await(
        AgentIdentityRoleAssign(agent_identity_id=42, target_role_id=3)
    )
    mocks["agent_identity_role_service"].unassign_role.assert_awaited_once_with(42, 4)

    assert isinstance(result, AgentUpdateResult)
    assert result.agent_id == 42
    assert result.agent_label == "new-label"
    assert result.target_role_ids == [1, 2, 3]


async def test_update_agent_skips_role_sync_when_target_role_ids_is_none() -> None:
    use_case, mocks = _build_use_case()
    dto = AgentUpdate(agent_label="new-label", target_role_ids=None)

    mocks["agent_identity_role_service"].list_role_ids.return_value = [1, 2]

    result = await use_case.update_agent(42, dto)

    mocks["agent_identity_service"].get_by_id.assert_awaited_once_with(42)
    mocks["agent_identity_service"].update_label.assert_awaited_once_with(42, "new-label")
    mocks["target_role_service"].get_roles_by_ids.assert_not_called()
    mocks["agent_identity_role_service"].assign_role.assert_not_called()
    mocks["agent_identity_role_service"].unassign_role.assert_not_called()
    mocks["agent_identity_role_service"].list_role_ids.assert_awaited_once_with(42)

    assert isinstance(result, AgentUpdateResult)
    assert result.agent_id == 42
    assert result.agent_label == "new-label"
    assert result.target_role_ids == [1, 2]


async def test_update_agent_raises_not_found_when_agent_missing() -> None:
    use_case, mocks = _build_use_case()
    dto = AgentUpdate(agent_label="new-label", target_role_ids=[1])

    mocks["agent_identity_service"].get_by_id.side_effect = AgentIdentityNotFoundError

    with pytest.raises(AgentIdentityNotFoundError):
        await use_case.update_agent(999, dto)

    mocks["agent_identity_service"].get_by_id.assert_awaited_once_with(999)
    mocks["agent_identity_service"].update_label.assert_not_called()
    mocks["target_role_service"].get_roles_by_ids.assert_not_called()
    mocks["agent_identity_role_service"].assign_role.assert_not_called()


async def test_update_agent_raises_not_found_when_roles_missing() -> None:
    use_case, mocks = _build_use_case()
    dto = AgentUpdate(agent_label="new-label", target_role_ids=[1, 999])

    mocks["target_role_service"].get_roles_by_ids.return_value = [Mock(id=1)]
    mocks["agent_identity_role_service"].list_role_ids.return_value = []

    with pytest.raises(TargetRoleNotFoundError):
        await use_case.update_agent(42, dto)

    mocks["target_role_service"].get_roles_by_ids.assert_awaited_once_with([1, 999])
    mocks["agent_identity_role_service"].assign_role.assert_not_called()
    mocks["agent_identity_role_service"].unassign_role.assert_not_called()


async def test_update_agent_no_role_changes_when_ids_match_current() -> None:
    use_case, mocks = _build_use_case()
    dto = AgentUpdate(agent_label="new-label", target_role_ids=[1, 2])

    mocks["target_role_service"].get_roles_by_ids.return_value = [Mock(id=1), Mock(id=2)]
    mocks["agent_identity_role_service"].list_role_ids.return_value = [1, 2]

    result = await use_case.update_agent(42, dto)

    mocks["agent_identity_role_service"].assign_role.assert_not_called()
    mocks["agent_identity_role_service"].unassign_role.assert_not_called()

    assert result.target_role_ids == [1, 2]


async def test_update_agent_deduplicates_target_role_ids() -> None:
    use_case, mocks = _build_use_case()
    dto = AgentUpdate(agent_label="new-label", target_role_ids=[1, 1, 2])

    mocks["target_role_service"].get_roles_by_ids.return_value = [Mock(id=1), Mock(id=2)]
    mocks["agent_identity_role_service"].list_role_ids.return_value = []

    result = await use_case.update_agent(42, dto)

    # dedup should reduce to [1, 2]
    mocks["target_role_service"].get_roles_by_ids.assert_awaited_once_with([1, 2])
    assert result.target_role_ids == [1, 2]

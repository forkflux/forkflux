from unittest.mock import AsyncMock, Mock

import pytest
from forkflux_api.agents.exceptions import AgentIdentityNotFoundError
from forkflux_api.agents.services import AgentDeleteUseCase


def _build_use_case() -> tuple[AgentDeleteUseCase, dict[str, Mock]]:
    agent_identity_service = Mock()
    agent_identity_service.get_by_id = AsyncMock()
    agent_identity_service.delete = AsyncMock()
    agent_api_token_service = Mock()
    agent_api_token_service.revoke_token = AsyncMock()

    use_case = AgentDeleteUseCase(
        agent_identity_service=agent_identity_service,
        agent_api_token_service=agent_api_token_service,
        trace_id="trace-123",
    )
    return use_case, {
        "agent_identity_service": agent_identity_service,
        "agent_api_token_service": agent_api_token_service,
    }


async def test_delete_agent_verifies_then_revokes_then_deletes() -> None:
    use_case, mocks = _build_use_case()

    result = await use_case.delete_agent(42)

    mocks["agent_identity_service"].get_by_id.assert_awaited_once_with(42)
    mocks["agent_api_token_service"].revoke_token.assert_awaited_once_with(42)
    mocks["agent_identity_service"].delete.assert_awaited_once_with(42)
    assert result is None


async def test_delete_agent_raises_not_found_when_agent_missing() -> None:
    use_case, mocks = _build_use_case()
    mocks["agent_identity_service"].get_by_id.side_effect = AgentIdentityNotFoundError

    with pytest.raises(AgentIdentityNotFoundError):
        await use_case.delete_agent(999)

    mocks["agent_identity_service"].get_by_id.assert_awaited_once_with(999)
    mocks["agent_api_token_service"].revoke_token.assert_not_called()
    mocks["agent_identity_service"].delete.assert_not_called()

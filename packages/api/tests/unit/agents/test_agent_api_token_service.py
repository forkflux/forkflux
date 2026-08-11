import hashlib
from unittest.mock import AsyncMock, Mock

import pytest
from forkflux_api.agents.dto import AgentApiTokenCreate
from forkflux_api.agents.exceptions import AgentApiTokenNotFoundError
from forkflux_api.agents.services import AgentApiTokenService


async def test_agent_api_token_service_init_sets_repository_and_logger() -> None:
    repository = Mock()
    repository.get = AsyncMock()

    service = AgentApiTokenService(agent_api_token_repo=repository, trace_id="trace-123")

    assert service._agent_api_token_repo is repository
    assert service._logger is not None


async def test_agent_api_token_service_get_token_delegates_and_returns_token() -> None:
    expected_token = Mock(id=777, agent_id=17)
    repository = Mock()
    repository.get = AsyncMock(return_value=expected_token)
    repository.record_usage = AsyncMock()
    service = AgentApiTokenService(agent_api_token_repo=repository, trace_id="trace-123")

    token = await service.get_token(token_hash="token-hash-123")

    repository.get.assert_awaited_once_with("token-hash-123")
    repository.record_usage.assert_awaited_once_with(777)
    assert token is expected_token


async def test_agent_api_token_service_get_token_propagates_not_found_error() -> None:
    repository = Mock()
    repository.get = AsyncMock(side_effect=AgentApiTokenNotFoundError)
    repository.record_usage = AsyncMock()
    service = AgentApiTokenService(agent_api_token_repo=repository, trace_id="trace-123")

    with pytest.raises(AgentApiTokenNotFoundError):
        await service.get_token(token_hash="missing-token-hash")

    repository.get.assert_awaited_once_with("missing-token-hash")
    repository.record_usage.assert_not_awaited()


async def test_agent_api_token_service_create_token_delegates_and_returns_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dto = AgentApiTokenCreate(agent_id=17)
    repository = Mock()
    repository.create = AsyncMock(return_value=object())
    service = AgentApiTokenService(agent_api_token_repo=repository, trace_id="trace-123")
    monkeypatch.setattr("forkflux_api.agents.services.secrets.token_urlsafe", lambda _: "raw-token-123")

    token = await service.create_token(dto=dto)

    expected_hash = hashlib.sha256("raw-token-123".encode()).hexdigest()
    repository.create.assert_awaited_once_with(dto=dto, token_hash=expected_hash)
    assert token == "raw-token-123"


async def test_agent_api_token_service_revoke_token_delegates_and_returns_count() -> None:
    repository = Mock()
    repository.revoke = AsyncMock(return_value=2)
    service = AgentApiTokenService(agent_api_token_repo=repository, trace_id="trace-123")

    affected_count = await service.revoke_token(agent_id=17)

    repository.revoke.assert_awaited_once_with(17)
    assert affected_count == 2

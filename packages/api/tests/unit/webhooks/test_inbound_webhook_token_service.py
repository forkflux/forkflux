import hashlib
from unittest.mock import AsyncMock, Mock

import pytest
from forkflux_api.webhooks.exceptions import InboundWebhookTokenNotFoundError
from forkflux_api.webhooks.services import InboundWebhookTokenService


async def test_inbound_webhook_token_service_init_sets_repository_and_logger() -> None:
    repository = Mock()
    repository.get = AsyncMock()

    service = InboundWebhookTokenService(repo=repository, trace_id="trace-123")

    assert service.repo is repository
    assert service._logger is not None


async def test_inbound_webhook_token_service_get_token_delegates_and_returns_token() -> None:
    expected_token = Mock(id=777)
    repository = Mock()
    repository.get = AsyncMock(return_value=expected_token)
    repository.record_usage = AsyncMock()
    service = InboundWebhookTokenService(repo=repository, trace_id="trace-123")

    token = await service.get_token(token_hash="token-hash-123")

    repository.get.assert_awaited_once_with("token-hash-123")
    repository.record_usage.assert_awaited_once_with(777)
    assert token is expected_token


async def test_inbound_webhook_token_service_get_token_propagates_not_found_error() -> None:
    repository = Mock()
    repository.get = AsyncMock(side_effect=InboundWebhookTokenNotFoundError)
    repository.record_usage = AsyncMock()
    service = InboundWebhookTokenService(repo=repository, trace_id="trace-123")

    with pytest.raises(InboundWebhookTokenNotFoundError):
        await service.get_token(token_hash="missing-token-hash")

    repository.get.assert_awaited_once_with("missing-token-hash")
    repository.record_usage.assert_not_awaited()


async def test_inbound_webhook_token_service_create_token_generates_hashes_and_returns_raw_token_and_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository = Mock()
    expected_token = Mock(id=42)
    repository.create = AsyncMock(return_value=expected_token)
    service = InboundWebhookTokenService(repo=repository, trace_id="trace-123")
    monkeypatch.setattr("forkflux_api.webhooks.services.secrets.token_urlsafe", lambda _: "raw-token-123")

    raw_token, token = await service.create_token()

    expected_hash = hashlib.sha256("raw-token-123".encode()).hexdigest()
    repository.create.assert_awaited_once_with(token_hash=expected_hash)
    assert raw_token == "raw-token-123"
    assert token is expected_token


async def test_inbound_webhook_token_service_revoke_token_delegates_and_returns_count() -> None:
    repository = Mock()
    repository.revoke = AsyncMock(return_value=2)
    service = InboundWebhookTokenService(repo=repository, trace_id="trace-123")

    affected_count = await service.revoke_token(token_id=17)

    repository.revoke.assert_awaited_once_with(17)
    assert affected_count == 2


async def test_inbound_webhook_token_service_list_active_tokens_delegates_and_returns_tokens() -> None:
    expected_tokens = [Mock(id=1), Mock(id=2)]
    repository = Mock()
    repository.list_active = AsyncMock(return_value=expected_tokens)
    service = InboundWebhookTokenService(repo=repository, trace_id="trace-123")

    tokens = await service.list_active_tokens()

    repository.list_active.assert_awaited_once_with()
    assert tokens is expected_tokens

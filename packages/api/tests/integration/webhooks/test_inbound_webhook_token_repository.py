from datetime import datetime, timezone

import pytest
from forkflux_api.webhooks.exceptions import InboundWebhookTokenConflictError, InboundWebhookTokenNotFoundError
from forkflux_api.webhooks.models import InboundWebhookToken
from forkflux_api.webhooks.repositories import InboundWebhookTokenRepository
from sqlalchemy.ext.asyncio import AsyncSession
from tests.factories import InboundWebhookTokenFactory


async def test_inbound_webhook_token_repository_init_sets_session_and_logger(db_session: AsyncSession) -> None:
    repository = InboundWebhookTokenRepository(session=db_session, trace_id="trace-123")

    assert repository._session is db_session
    assert repository._logger is not None


async def test_inbound_webhook_token_repository_get_returns_active_token(db_session: AsyncSession) -> None:
    active_token = await InboundWebhookTokenFactory.create(
        db_session,
        token_hash="active-token-hash",
        is_active=True,
    )
    await InboundWebhookTokenFactory.create(
        db_session,
        token_hash="inactive-token-hash",
        is_active=False,
    )

    repository = InboundWebhookTokenRepository(session=db_session, trace_id="trace-123")

    token = await repository.get(token_hash="active-token-hash")

    assert isinstance(token, InboundWebhookToken)
    assert token.id == active_token.id
    assert token.token_hash == "active-token-hash"
    assert token.is_active is True


async def test_inbound_webhook_token_repository_get_raises_not_found_for_missing_token(
    db_session: AsyncSession,
) -> None:
    repository = InboundWebhookTokenRepository(session=db_session, trace_id="trace-123")

    with pytest.raises(InboundWebhookTokenNotFoundError):
        await repository.get(token_hash="does-not-exist")


async def test_inbound_webhook_token_repository_get_raises_not_found_for_inactive_token(
    db_session: AsyncSession,
) -> None:
    await InboundWebhookTokenFactory.create(
        db_session,
        token_hash="inactive-token-hash-2",
        is_active=False,
    )

    repository = InboundWebhookTokenRepository(session=db_session, trace_id="trace-123")

    with pytest.raises(InboundWebhookTokenNotFoundError):
        await repository.get(token_hash="inactive-token-hash-2")


async def test_inbound_webhook_token_repository_create_persists_and_returns_token(db_session: AsyncSession) -> None:
    repository = InboundWebhookTokenRepository(session=db_session, trace_id="trace-123")

    created_token = await repository.create(token_hash="token-create-hash-1")

    fetched_token = await db_session.get(InboundWebhookToken, created_token.id)

    assert isinstance(created_token, InboundWebhookToken)
    assert created_token.id is not None
    assert created_token.token_hash == "token-create-hash-1"
    assert created_token.is_active is True
    assert created_token.created_at is not None
    assert created_token.last_used_at is None
    assert created_token.revoked_at is None
    assert fetched_token is not None
    assert fetched_token.token_hash == "token-create-hash-1"
    assert fetched_token.is_active is True


async def test_inbound_webhook_token_repository_create_raises_conflict_on_duplicate_token_hash(
    db_session: AsyncSession,
) -> None:
    await InboundWebhookTokenFactory.create(
        db_session,
        token_hash="duplicate-token-hash",
    )

    repository = InboundWebhookTokenRepository(session=db_session, trace_id="trace-123")

    with pytest.raises(InboundWebhookTokenConflictError):
        await repository.create(token_hash="duplicate-token-hash")


async def test_inbound_webhook_token_repository_revoke_revokes_active_token(db_session: AsyncSession) -> None:
    active_token = await InboundWebhookTokenFactory.create(
        db_session,
        token_hash="active-revoke-hash-1",
        is_active=True,
    )
    await InboundWebhookTokenFactory.create(
        db_session,
        token_hash="inactive-revoke-hash-1",
        is_active=False,
    )

    repository = InboundWebhookTokenRepository(session=db_session, trace_id="trace-123")

    affected_count = await repository.revoke(token_id=active_token.id)

    refreshed_token = await db_session.get(InboundWebhookToken, active_token.id)

    assert affected_count == 1
    assert refreshed_token is not None
    assert refreshed_token.is_active is False
    assert refreshed_token.revoked_at is not None

    with pytest.raises(InboundWebhookTokenNotFoundError):
        await repository.get(token_hash="active-revoke-hash-1")


async def test_inbound_webhook_token_repository_revoke_returns_zero_when_no_active_token(
    db_session: AsyncSession,
) -> None:
    inactive_token = await InboundWebhookTokenFactory.create(
        db_session,
        token_hash="already-revoked-hash-1",
        is_active=False,
    )

    repository = InboundWebhookTokenRepository(session=db_session, trace_id="trace-123")

    affected_count = await repository.revoke(token_id=inactive_token.id)

    assert affected_count == 0


async def test_inbound_webhook_token_repository_revoke_returns_zero_for_missing_token(
    db_session: AsyncSession,
) -> None:
    repository = InboundWebhookTokenRepository(session=db_session, trace_id="trace-123")

    affected_count = await repository.revoke(token_id=999_999)

    assert affected_count == 0


async def test_inbound_webhook_token_repository_persists_last_used_at(db_session: AsyncSession) -> None:
    last_used_at = datetime(2026, 8, 1, 12, 0, 0, tzinfo=timezone.utc)
    token = await InboundWebhookTokenFactory.create(
        db_session,
        token_hash="last-used-token-hash",
        last_used_at=last_used_at,
    )

    fetched_token = await db_session.get(InboundWebhookToken, token.id)

    assert fetched_token is not None
    assert fetched_token.last_used_at is not None
    assert fetched_token.last_used_at == last_used_at


async def test_inbound_webhook_token_repository_record_usage_sets_last_used_at(db_session: AsyncSession) -> None:
    token = await InboundWebhookTokenFactory.create(
        db_session,
        token_hash="record-usage-token-hash",
        is_active=True,
        last_used_at=None,
    )

    repository = InboundWebhookTokenRepository(session=db_session, trace_id="trace-123")

    await repository.record_usage(token_id=token.id)

    refreshed_token = await db_session.get(InboundWebhookToken, token.id)

    assert refreshed_token is not None
    assert refreshed_token.last_used_at is not None

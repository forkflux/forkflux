from datetime import datetime, timezone

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from tests.factories import InboundWebhookTokenFactory


async def test_list_inbound_webhook_tokens_returns_200_with_only_active_tokens(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    active_token = await InboundWebhookTokenFactory.create(db_session, is_active=True)
    await InboundWebhookTokenFactory.create(db_session, is_active=False)

    response = await client.get("/api/v1/ui/webhooks/inbound-tokens")

    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 1

    item = payload[0]
    assert item["id"] == active_token.id
    assert item["created_at"] is not None
    assert item["last_used_at"] is None


async def test_list_inbound_webhook_tokens_returns_200_with_last_used_at_when_set(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    last_used_at = datetime.now(timezone.utc)
    active_token = await InboundWebhookTokenFactory.create(
        db_session,
        is_active=True,
        last_used_at=last_used_at,
    )

    response = await client.get("/api/v1/ui/webhooks/inbound-tokens")

    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 1
    assert payload[0]["id"] == active_token.id
    assert payload[0]["last_used_at"] is not None


async def test_list_inbound_webhook_tokens_returns_200_with_empty_list_when_no_active_tokens(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await InboundWebhookTokenFactory.create(db_session, is_active=False)

    response = await client.get("/api/v1/ui/webhooks/inbound-tokens")

    assert response.status_code == 200
    assert response.json() == []

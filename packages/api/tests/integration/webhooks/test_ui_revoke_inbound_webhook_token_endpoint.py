from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from tests.factories import InboundWebhookTokenFactory


async def test_revoke_inbound_webhook_token_returns_204_and_revokes_active_token(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    token = await InboundWebhookTokenFactory.create(db_session, is_active=True)

    response = await client.delete(f"/api/v1/ui/webhooks/inbound-tokens/{token.id}")

    assert response.status_code == 204
    assert response.content == b""

    await db_session.refresh(token)
    assert token.is_active is False
    assert token.revoked_at is not None


async def test_revoke_inbound_webhook_token_returns_422_when_token_does_not_exist(
    client: AsyncClient,
) -> None:
    response = await client.delete("/api/v1/ui/webhooks/inbound-tokens/999_999")

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail[0]["loc"] == ["path", "token_id"]
    assert detail[0]["type"] == "inbound_webhook_token.not_found"
    assert detail[0]["input"] == 999_999


async def test_revoke_inbound_webhook_token_returns_422_when_token_is_already_inactive(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    token = await InboundWebhookTokenFactory.create(db_session, is_active=False)

    response = await client.delete(f"/api/v1/ui/webhooks/inbound-tokens/{token.id}")

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail[0]["loc"] == ["path", "token_id"]
    assert detail[0]["type"] == "inbound_webhook_token.not_found"
    assert detail[0]["input"] == token.id

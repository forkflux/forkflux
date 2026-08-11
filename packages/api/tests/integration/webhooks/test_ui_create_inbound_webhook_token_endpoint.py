import hashlib

from forkflux_api.webhooks.models import InboundWebhookToken
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


async def test_create_inbound_webhook_token_returns_201_and_persists_token(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    response = await client.post("/api/v1/ui/webhooks/inbound-tokens")

    assert response.status_code == 201
    body = response.json()
    assert body["token_id"]
    assert body["api_token"]

    token_hash = hashlib.sha256(body["api_token"].encode()).hexdigest()
    token = (
        await db_session.execute(select(InboundWebhookToken).where(InboundWebhookToken.token_hash == token_hash))
    ).scalar_one()
    assert token.id == body["token_id"]
    assert token.is_active is True
    assert token.revoked_at is None

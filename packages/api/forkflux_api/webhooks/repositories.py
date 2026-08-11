from datetime import datetime, timezone

import structlog
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from forkflux_api.webhooks.exceptions import InboundWebhookTokenConflictError, InboundWebhookTokenNotFoundError
from forkflux_api.webhooks.models import InboundWebhookToken


class InboundWebhookTokenRepository:
    def __init__(self, session: AsyncSession, trace_id: str) -> None:
        self._session = session
        self._logger = structlog.get_logger().bind(cls=self.__class__.__name__, trace_id=trace_id)

    async def get(self, token_hash: str) -> InboundWebhookToken:
        result = await self._session.execute(
            select(InboundWebhookToken).where(
                InboundWebhookToken.token_hash == token_hash,
                InboundWebhookToken.is_active.is_(True),
            )
        )
        token = result.scalar_one_or_none()
        if token is None:
            raise InboundWebhookTokenNotFoundError

        return token

    async def list_active(self) -> list[InboundWebhookToken]:
        result = await self._session.execute(
            select(InboundWebhookToken).where(InboundWebhookToken.is_active.is_(True)).order_by(InboundWebhookToken.id)
        )
        return list(result.scalars().all())

    async def create(self, token_hash: str) -> InboundWebhookToken:
        agent_api_token = InboundWebhookToken(
            token_hash=token_hash,
            is_active=True,
            created_at=datetime.now(timezone.utc),
        )

        self._session.add(agent_api_token)
        try:
            await self._session.flush()
        except IntegrityError as err:
            await self._session.rollback()
            raise InboundWebhookTokenConflictError from err

        return agent_api_token

    async def record_usage(self, token_id: int) -> None:
        last_used_at = datetime.now(timezone.utc)
        await self._session.execute(
            update(InboundWebhookToken).where(InboundWebhookToken.id == token_id).values(last_used_at=last_used_at)
        )
        await self._session.flush()

    async def revoke(self, token_id: int) -> int:
        revoked_at = datetime.now(timezone.utc)
        result = await self._session.execute(
            update(InboundWebhookToken)
            .where(
                InboundWebhookToken.id == token_id,
                InboundWebhookToken.is_active.is_(True),
            )
            .values(
                is_active=False,
                revoked_at=revoked_at,
            )
        )
        await self._session.flush()

        return result.rowcount or 0  # type: ignore[attr-defined]

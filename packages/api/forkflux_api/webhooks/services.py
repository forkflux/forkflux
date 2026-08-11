import hashlib
import secrets

import structlog

from forkflux_api.webhooks.models import InboundWebhookToken
from forkflux_api.webhooks.repositories import InboundWebhookTokenRepository


class InboundWebhookTokenService:
    def __init__(self, repo: InboundWebhookTokenRepository, trace_id: str) -> None:
        self._logger = structlog.get_logger().bind(cls=self.__class__.__name__, trace_id=trace_id)
        self.repo = repo

    async def get_token(self, token_hash: str) -> InboundWebhookToken:
        log = self._logger.bind(method="get_token", token_hash=token_hash)
        log.info("operation_started")

        token = await self.repo.get(token_hash)
        await self.repo.record_usage(token.id)

        log.info("operation_completed", token_id=token.id)
        return token

    async def list_active_tokens(self) -> list[InboundWebhookToken]:
        log = self._logger.bind(method="list_active_tokens")
        log.info("operation_started")

        tokens = await self.repo.list_active()

        log.info("operation_completed", tokens_count=len(tokens))
        return tokens

    async def create_token(self) -> tuple[str, InboundWebhookToken]:
        log = self._logger.bind(method="create_token")
        log.info("operation_started")

        raw_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
        token = await self.repo.create(token_hash=token_hash)

        log.info("operation_completed", token_id=token.id)
        return raw_token, token

    async def revoke_token(self, token_id: int) -> int:
        log = self._logger.bind(method="revoke_token", token_id=token_id)
        log.info("operation_started")

        revoked_count = await self.repo.revoke(token_id)

        log.info("operation_completed", revoked_count=revoked_count)
        return revoked_count

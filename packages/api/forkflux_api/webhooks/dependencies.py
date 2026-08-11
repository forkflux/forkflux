from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from forkflux_api.agents.dependencies import get_target_role_service
from forkflux_api.agents.exceptions import TargetRoleNotFoundError
from forkflux_api.agents.models import TargetRole
from forkflux_api.agents.services import TargetRoleService
from forkflux_api.database import get_session
from forkflux_api.jobs.api_exceptions import TargetRoleValidationError
from forkflux_api.jobs.mcp_schemas import HandoffJobCreateRequest
from forkflux_api.webhooks.repositories import InboundWebhookTokenRepository
from forkflux_api.webhooks.services import InboundWebhookTokenService


def get_trace_id(request: Request) -> str:
    return request.state.trace_id


def get_inbound_webhook_token_repo(
    session: AsyncSession = Depends(get_session), trace_id: str = Depends(get_trace_id)
) -> InboundWebhookTokenRepository:
    return InboundWebhookTokenRepository(session=session, trace_id=trace_id)


def get_inbound_webhook_token_service(
    repository: InboundWebhookTokenRepository = Depends(get_inbound_webhook_token_repo),
    trace_id: str = Depends(get_trace_id),
) -> InboundWebhookTokenService:
    return InboundWebhookTokenService(repo=repository, trace_id=trace_id)


async def validate_target_role(
    job_data: HandoffJobCreateRequest,
    service: TargetRoleService = Depends(get_target_role_service),
) -> TargetRole:
    try:
        target_role = await service.get_by_role_key(role_key=job_data.target_role_key)
        return target_role
    except TargetRoleNotFoundError:
        raise TargetRoleValidationError(field_name="target_role_key", value=job_data.target_role_key)

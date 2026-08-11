from fastapi import APIRouter, Depends
from fastapi import status as http_status

from forkflux_api.webhooks.api_exceptions import InboundWebhookTokenNotFoundValidationError
from forkflux_api.webhooks.dependencies import get_inbound_webhook_token_service
from forkflux_api.webhooks.services import InboundWebhookTokenService
from forkflux_api.webhooks.ui_schemas import CreateInboundWebhookTokenResponse, ListInboundWebhookTokenResponse

router = APIRouter(prefix="/webhooks", tags=["ui"])


@router.get("/inbound-tokens", response_model=list[ListInboundWebhookTokenResponse])
async def list_inbound_webhook_tokens(
    service: InboundWebhookTokenService = Depends(get_inbound_webhook_token_service),
):
    tokens = await service.list_active_tokens()
    return tokens


@router.post(
    "/inbound-tokens",
    response_model=CreateInboundWebhookTokenResponse,
    status_code=http_status.HTTP_201_CREATED,
)
async def create_inbound_webhook_token(
    service: InboundWebhookTokenService = Depends(get_inbound_webhook_token_service),
):
    raw_token, token = await service.create_token()
    return CreateInboundWebhookTokenResponse(token_id=token.id, api_token=raw_token)


@router.delete("/inbound-tokens/{token_id}", status_code=http_status.HTTP_204_NO_CONTENT)
async def revoke_inbound_webhook_token(
    token_id: int,
    service: InboundWebhookTokenService = Depends(get_inbound_webhook_token_service),
):
    revoked_count = await service.revoke_token(token_id)
    if revoked_count == 0:
        raise InboundWebhookTokenNotFoundValidationError(field_name="token_id", value=token_id, loc="path")
    return None

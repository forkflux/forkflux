from forkflux_api.exceptions import BaseValidationError


class InboundWebhookTokenNotFoundValidationError(BaseValidationError):
    code = "inbound_webhook_token.not_found"
    msg = "Inbound webhook token not found."

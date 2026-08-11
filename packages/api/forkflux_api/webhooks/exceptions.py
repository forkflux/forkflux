class InboundWebhookTokenNotFoundError(Exception):
    code = "inbound_webhook_token.not_found"
    msg = "Inbound webhook token not found."


class InboundWebhookTokenConflictError(Exception):
    code = "inbound_webhook_token.conflict"
    msg = "Inbound webhook token conflicts with existing data constraints."

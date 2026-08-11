from datetime import datetime

from pydantic import BaseModel, ConfigDict


class CreateInboundWebhookTokenResponse(BaseModel):
    token_id: int
    api_token: str


class ListInboundWebhookTokenResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    last_used_at: datetime | None

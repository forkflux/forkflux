from fastapi import APIRouter, Depends
from fastapi import status as http_status

from forkflux_api.agents.models import TargetRole
from forkflux_api.dependencies import verify_inbound_webhook_token
from forkflux_api.jobs.dependencies import (
    get_handoff_job_service,
    validate_blocked_by_jobs,
    validate_parent_job,
    validate_routing_rules,
)
from forkflux_api.jobs.dto import RoutingRuleCreate
from forkflux_api.jobs.mcp_schemas import HandoffJobCreateRequest, HandoffJobCreateResponse
from forkflux_api.jobs.services import HandoffJobService
from forkflux_api.webhooks.dependencies import validate_target_role

router = APIRouter(prefix="/webhooks", tags=["webhooks"], dependencies=[Depends(verify_inbound_webhook_token)])


@router.post(
    "/jobs",
    response_model=HandoffJobCreateResponse,
    status_code=http_status.HTTP_201_CREATED,
    dependencies=[Depends(validate_parent_job), Depends(validate_blocked_by_jobs)],
)
async def create_job(
    job_data: HandoffJobCreateRequest,
    valid_target_role: TargetRole = Depends(validate_target_role),
    resolved_routing_rules: list[RoutingRuleCreate] | None = Depends(validate_routing_rules),
    job_service: HandoffJobService = Depends(get_handoff_job_service),
):
    job_id = await job_service.create_job(
        job_data,
        valid_target_role.id,
        None,
        routing_rules=resolved_routing_rules,
    )
    return {"job_id": job_id}

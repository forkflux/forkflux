from fastapi import APIRouter, Depends
from fastapi import status as http_status

from forkflux_api.agents.api_exceptions import (
    AgentIdentityNotFoundValidationError,
    TargetRoleConflictValidationError,
    TargetRoleNotFoundValidationError,
)
from forkflux_api.agents.dependencies import (
    get_agent_api_token_service,
    get_agent_delete_use_case,
    get_agent_identity_service,
    get_agent_registration_use_case,
    get_agent_update_use_case,
    get_target_role_service,
)
from forkflux_api.agents.dto import (
    AgentApiTokenCreate,
    AgentRegistration,
    AgentUpdate,
    TargetRoleCreate,
    TargetRoleUpdate,
)
from forkflux_api.agents.exceptions import (
    AgentIdentityNotFoundError,
    TargetRoleConflictError,
    TargetRoleNotFoundError,
)
from forkflux_api.agents.services import (
    AgentApiTokenService,
    AgentDeleteUseCase,
    AgentIdentityService,
    AgentRegistrationUseCase,
    AgentUpdateUseCase,
    TargetRoleService,
)
from forkflux_api.agents.ui_schemas import (
    CreateAgentRequest,
    CreateAgentResponse,
    CreateAgentTokenResponse,
    CreateRoleRequest,
    ListAgentsResponse,
    ListRolesResponse,
    UpdateAgentRequest,
    UpdateAgentResponse,
    UpdateRoleRequest,
)

router = APIRouter(prefix="/agents", tags=["ui"])


@router.get("", response_model=list[ListAgentsResponse])
async def list_all_agents(service: AgentIdentityService = Depends(get_agent_identity_service)):
    agents = await service.list_with_roles()
    return agents


@router.post("", response_model=CreateAgentResponse, status_code=http_status.HTTP_201_CREATED)
async def create_agent(
    agent_data: CreateAgentRequest,
    use_case: AgentRegistrationUseCase = Depends(get_agent_registration_use_case),
):
    dto = AgentRegistration(
        agent_label=agent_data.agent_label,
        target_role_ids=agent_data.target_role_ids,
    )
    try:
        result = await use_case.register_agent(dto)
    except TargetRoleNotFoundError as err:
        raise TargetRoleNotFoundValidationError(
            field_name="target_role_ids", value=agent_data.target_role_ids, loc="body", detail=err.msg
        )
    return result


@router.post(
    "/{agent_id}/tokens",
    response_model=CreateAgentTokenResponse,
    status_code=http_status.HTTP_201_CREATED,
)
async def create_agent_token(
    agent_id: int,
    agent_identity_service: AgentIdentityService = Depends(get_agent_identity_service),
    token_service: AgentApiTokenService = Depends(get_agent_api_token_service),
):
    try:
        await agent_identity_service.get_by_id(agent_id)
    except AgentIdentityNotFoundError as err:
        raise AgentIdentityNotFoundValidationError(field_name="agent_id", value=agent_id, loc="path", detail=err.msg)

    dto = AgentApiTokenCreate(agent_id=agent_id)
    raw_token = await token_service.create_token(dto)
    return CreateAgentTokenResponse(agent_id=agent_id, api_token=raw_token)


@router.delete("/{agent_id}/tokens", status_code=http_status.HTTP_204_NO_CONTENT)
async def remove_agent_token(
    agent_id: int,
    agent_identity_service: AgentIdentityService = Depends(get_agent_identity_service),
    token_service: AgentApiTokenService = Depends(get_agent_api_token_service),
):
    try:
        await agent_identity_service.get_by_id(agent_id)
    except AgentIdentityNotFoundError as err:
        raise AgentIdentityNotFoundValidationError(field_name="agent_id", value=agent_id, loc="path", detail=err.msg)

    await token_service.revoke_token(agent_id)
    return None


@router.patch("/{agent_id}", response_model=UpdateAgentResponse)
async def update_agent(
    agent_id: int,
    agent_data: UpdateAgentRequest,
    use_case: AgentUpdateUseCase = Depends(get_agent_update_use_case),
):
    dto = AgentUpdate(
        agent_label=agent_data.agent_label,
        target_role_ids=agent_data.target_role_ids,
    )
    try:
        result = await use_case.update_agent(agent_id, dto)
    except AgentIdentityNotFoundError as err:
        raise AgentIdentityNotFoundValidationError(field_name="agent_id", value=agent_id, loc="path", detail=err.msg)
    except TargetRoleNotFoundError as err:
        raise TargetRoleNotFoundValidationError(
            field_name="target_role_ids", value=agent_data.target_role_ids, loc="body", detail=err.msg
        )
    return result


@router.get("/roles", response_model=list[ListRolesResponse])
async def list_roles(service: TargetRoleService = Depends(get_target_role_service)):
    roles = await service.get_all_roles()
    return roles


@router.post("/roles", response_model=ListRolesResponse, status_code=http_status.HTTP_201_CREATED)
async def create_role(
    role_data: CreateRoleRequest,
    service: TargetRoleService = Depends(get_target_role_service),
):
    dto = TargetRoleCreate(role_key=role_data.role_key, role_label=role_data.role_label)
    try:
        role = await service.create_role(dto)
    except TargetRoleConflictError as err:
        raise TargetRoleConflictValidationError(
            field_name="role_key", value=role_data.role_key, loc="body", detail=err.msg
        )
    return role


@router.patch("/roles/{role_id}", response_model=ListRolesResponse)
async def update_role(
    role_id: int,
    role_data: UpdateRoleRequest,
    service: TargetRoleService = Depends(get_target_role_service),
):
    dto = TargetRoleUpdate(role_key=role_data.role_key, role_label=role_data.role_label)
    try:
        role = await service.update_role(role_id, dto)
    except TargetRoleNotFoundError as err:
        raise TargetRoleNotFoundValidationError(field_name="role_id", value=role_id, loc="path", detail=err.msg)
    except TargetRoleConflictError as err:
        raise TargetRoleConflictValidationError(
            field_name="role_key", value=role_data.role_key, loc="body", detail=err.msg
        )
    return role


@router.delete("/roles/{role_id}", status_code=http_status.HTTP_204_NO_CONTENT)
async def delete_role(
    role_id: int,
    service: TargetRoleService = Depends(get_target_role_service),
):
    try:
        await service.delete_role(role_id)
    except TargetRoleNotFoundError as err:
        raise TargetRoleNotFoundValidationError(field_name="role_id", value=role_id, loc="path", detail=err.msg)
    return None


@router.delete("/{agent_id}", status_code=http_status.HTTP_204_NO_CONTENT)
async def delete_agent(
    agent_id: int,
    use_case: AgentDeleteUseCase = Depends(get_agent_delete_use_case),
):
    try:
        await use_case.delete_agent(agent_id)
    except AgentIdentityNotFoundError as err:
        raise AgentIdentityNotFoundValidationError(field_name="agent_id", value=agent_id, loc="path", detail=err.msg)
    return None

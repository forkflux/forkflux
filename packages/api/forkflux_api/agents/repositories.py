from datetime import datetime, timezone
from typing import List

import structlog
from sqlalchemy import delete, exists, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from forkflux_api.agents.dto import (
    AgentApiTokenCreate,
    AgentIdentityCreate,
    AgentIdentityRoleAssign,
    TargetRoleCreate,
    TargetRoleUpdate,
)
from forkflux_api.agents.exceptions import (
    AgentApiTokenConflictError,
    AgentApiTokenNotFoundError,
    AgentIdentityConflictError,
    AgentIdentityNotFoundError,
    AgentIdentityRoleConflictError,
    AgentIdentityRoleNotFoundError,
    TargetRoleConflictError,
    TargetRoleNotFoundError,
)
from forkflux_api.agents.models import AgentApiToken, AgentIdentity, AgentIdentityRole, TargetRole

_ACTIVE_FILTER = TargetRole.is_deleted.is_(False)
_AGENT_ACTIVE_FILTER = AgentIdentity.is_deleted.is_(False)


class TargetRoleRepository:
    def __init__(self, session: AsyncSession, trace_id: str) -> None:
        self._session = session
        self._logger = structlog.get_logger().bind(cls=self.__class__.__name__, trace_id=trace_id)

    async def list(self) -> list[TargetRole]:
        result = await self._session.execute(select(TargetRole).where(_ACTIVE_FILTER))
        return list(result.scalars().all())

    async def list_by_ids(self, ids: List[int]) -> List[TargetRole]:
        if not ids:
            return []

        result = await self._session.execute(select(TargetRole).where(TargetRole.id.in_(ids), _ACTIVE_FILTER))
        return list(result.scalars().all())

    async def get_by_role_key(self, role_key: str) -> TargetRole:
        result = await self._session.execute(select(TargetRole).where(TargetRole.role_key == role_key, _ACTIVE_FILTER))
        target_role = result.scalar_one_or_none()
        if target_role is None:
            raise TargetRoleNotFoundError

        return target_role

    async def exists(self, role_key: str) -> bool:
        log = self._logger.bind(method="exists", role_key=role_key)
        result = await self._session.execute(select(exists().where(TargetRole.role_key == role_key, _ACTIVE_FILTER)))
        role_exists = result.scalar_one()

        if role_exists:
            log.info("target_role_exists_hit")
        else:
            log.info("target_role_exists_miss")

        return role_exists

    async def create(self, dto: TargetRoleCreate) -> TargetRole:
        target_role = TargetRole(
            role_key=dto.role_key,
            role_label=dto.role_label,
            created_at=datetime.now(timezone.utc),
            is_deleted=False,
        )

        self._session.add(target_role)
        try:
            await self._session.flush()
        except IntegrityError as err:
            await self._session.rollback()
            raise TargetRoleConflictError from err

        return target_role

    async def update(self, role_id: int, dto: TargetRoleUpdate) -> TargetRole:
        log = self._logger.bind(method="update", role_id=role_id)
        result = await self._session.execute(select(TargetRole).where(TargetRole.id == role_id, _ACTIVE_FILTER))
        target_role = result.scalar_one_or_none()
        if target_role is None:
            log.info("target_role_update_miss")
            raise TargetRoleNotFoundError

        target_role.role_key = dto.role_key
        target_role.role_label = dto.role_label

        try:
            await self._session.flush()
        except IntegrityError as err:
            await self._session.rollback()
            raise TargetRoleConflictError from err

        log.info("target_role_updated")
        return target_role

    async def delete(self, role_id: int) -> None:
        log = self._logger.bind(method="delete", role_id=role_id)
        result = await self._session.execute(
            update(TargetRole).where(TargetRole.id == role_id, _ACTIVE_FILTER).values(is_deleted=True)
        )

        updated_count = result.rowcount or 0  # type: ignore[attr-defined]

        if updated_count == 0:
            log.info("target_role_delete_miss")
            raise TargetRoleNotFoundError

        await self._session.flush()

        log.info("target_role_deleted")


class AgentApiTokenRepository:
    def __init__(self, session: AsyncSession, trace_id: str) -> None:
        self._session = session
        self._logger = structlog.get_logger().bind(cls=self.__class__.__name__, trace_id=trace_id)

    async def get(self, token_hash: str) -> AgentApiToken:
        result = await self._session.execute(
            select(AgentApiToken)
            .join(AgentIdentity, AgentIdentity.id == AgentApiToken.agent_id)
            .where(
                AgentApiToken.token_hash == token_hash,
                AgentApiToken.is_active.is_(True),
                _AGENT_ACTIVE_FILTER,
            )
        )
        token = result.scalar_one_or_none()
        if token is None:
            raise AgentApiTokenNotFoundError

        return token

    async def create(self, dto: AgentApiTokenCreate, token_hash: str) -> AgentApiToken:
        agent_api_token = AgentApiToken(
            token_hash=token_hash,
            agent_id=dto.agent_id,
            is_active=True,
            created_at=datetime.now(timezone.utc),
        )

        self._session.add(agent_api_token)
        try:
            await self._session.flush()
        except IntegrityError as err:
            await self._session.rollback()
            raise AgentApiTokenConflictError from err

        return agent_api_token

    async def record_usage(self, token_id: int) -> None:
        last_used_at = datetime.now(timezone.utc)
        await self._session.execute(
            update(AgentApiToken).where(AgentApiToken.id == token_id).values(last_used_at=last_used_at)
        )
        await self._session.flush()

    async def revoke(self, agent_id: int) -> int:
        revoked_at = datetime.now(timezone.utc)
        result = await self._session.execute(
            update(AgentApiToken)
            .where(
                AgentApiToken.agent_id == agent_id,
                AgentApiToken.is_active.is_(True),
            )
            .values(
                is_active=False,
                revoked_at=revoked_at,
            )
        )
        await self._session.flush()

        return result.rowcount or 0  # type: ignore[attr-defined]


class AgentIdentityRepository:
    def __init__(self, session: AsyncSession, trace_id: str) -> None:
        self._session = session
        self._logger = structlog.get_logger().bind(cls=self.__class__.__name__, trace_id=trace_id)

    async def list(self) -> list[AgentIdentity]:
        result = await self._session.execute(select(AgentIdentity).where(_AGENT_ACTIVE_FILTER))
        return list(result.scalars().all())

    async def list_with_roles(self) -> List[AgentIdentity]:
        log = self._logger.bind(method="list_with_roles")
        log.info("operation_started")

        result = await self._session.execute(
            select(AgentIdentity)
            .where(_AGENT_ACTIVE_FILTER)
            .options(
                selectinload(
                    AgentIdentity.role_assignments.and_(AgentIdentityRole.target_role.has(_ACTIVE_FILTER))
                ).selectinload(AgentIdentityRole.target_role)
            )
        )
        agents = list(result.scalars().all())

        log.info("operation_completed", agents_count=len(agents))
        return agents

    async def get_by_id(self, agent_identity_id: int) -> AgentIdentity:
        result = await self._session.execute(
            select(AgentIdentity).where(AgentIdentity.id == agent_identity_id, _AGENT_ACTIVE_FILTER)
        )
        agent_identity = result.scalar_one_or_none()
        if agent_identity is None:
            raise AgentIdentityNotFoundError

        return agent_identity

    async def create(self, dto: AgentIdentityCreate) -> AgentIdentity:
        agent_identity = AgentIdentity(
            agent_label=dto.agent_label,
            is_deleted=False,
            created_at=datetime.now(timezone.utc),
        )

        self._session.add(agent_identity)
        try:
            await self._session.flush()
        except IntegrityError as err:
            await self._session.rollback()
            raise AgentIdentityConflictError from err

        return agent_identity

    async def update_label(self, agent_identity_id: int, agent_label: str) -> AgentIdentity:
        log = self._logger.bind(method="update_label", agent_identity_id=agent_identity_id)
        result = await self._session.execute(
            select(AgentIdentity).where(AgentIdentity.id == agent_identity_id, _AGENT_ACTIVE_FILTER)
        )
        agent_identity = result.scalar_one_or_none()
        if agent_identity is None:
            log.info("agent_identity_update_miss")
            raise AgentIdentityNotFoundError

        agent_identity.agent_label = agent_label

        try:
            await self._session.flush()
        except IntegrityError as err:
            await self._session.rollback()
            raise AgentIdentityConflictError from err

        log.info("agent_identity_label_updated")
        return agent_identity

    async def delete(self, agent_identity_id: int) -> None:
        log = self._logger.bind(method="delete", agent_identity_id=agent_identity_id)
        result = await self._session.execute(
            update(AgentIdentity)
            .where(AgentIdentity.id == agent_identity_id, _AGENT_ACTIVE_FILTER)
            .values(is_deleted=True)
        )

        updated_count = result.rowcount or 0  # type: ignore[attr-defined]

        if updated_count == 0:
            log.info("agent_identity_delete_miss")
            raise AgentIdentityNotFoundError

        await self._session.flush()

        log.info("agent_identity_deleted")


class AgentIdentityRoleRepository:
    def __init__(self, session: AsyncSession, trace_id: str) -> None:
        self._session = session
        self._logger = structlog.get_logger().bind(cls=self.__class__.__name__, trace_id=trace_id)

    async def assign(self, dto: AgentIdentityRoleAssign) -> AgentIdentityRole:
        role_assignment = AgentIdentityRole(
            agent_identity_id=dto.agent_identity_id,
            target_role_id=dto.target_role_id,
            created_at=datetime.now(timezone.utc),
        )

        self._session.add(role_assignment)
        try:
            await self._session.flush()
        except IntegrityError as err:
            await self._session.rollback()
            raise AgentIdentityRoleConflictError from err

        return role_assignment

    async def list_role_ids_for_agent(self, agent_identity_id: int) -> list[int]:
        rows = await self._session.execute(
            select(AgentIdentityRole.target_role_id)
            .join(AgentIdentity, AgentIdentity.id == AgentIdentityRole.agent_identity_id)
            .join(TargetRole, TargetRole.id == AgentIdentityRole.target_role_id)
            .where(
                AgentIdentityRole.agent_identity_id == agent_identity_id,
                _AGENT_ACTIVE_FILTER,
                _ACTIVE_FILTER,
            )
            .order_by(AgentIdentityRole.target_role_id.asc())
        )
        return [row[0] for row in rows.all()]

    async def remove(self, agent_identity_id: int, target_role_id: int) -> None:
        result = await self._session.execute(
            delete(AgentIdentityRole).where(
                AgentIdentityRole.agent_identity_id == agent_identity_id,
                AgentIdentityRole.target_role_id == target_role_id,
            )
        )

        deleted_count = result.rowcount or 0  # type: ignore[attr-defined]
        if deleted_count == 0:
            raise AgentIdentityRoleNotFoundError

        await self._session.flush()

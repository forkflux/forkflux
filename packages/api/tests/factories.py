import hashlib
from datetime import datetime, timezone
from itertools import count
from typing import Any, TypeVar

from forkflux_api.agents.models import AgentApiToken, AgentIdentity, AgentIdentityRole, TargetRole
from forkflux_api.jobs.constants import (
    DependencyTypeEnum,
    JobPriorityEnum,
    JobStatusEnum,
    SourceRequesterTypeEnum,
)
from forkflux_api.jobs.models import HandoffJob, JobArtifact, JobDependency, JobEvent
from forkflux_api.profile.models import Profile
from forkflux_api.webhooks.models import InboundWebhookToken
from polyfactory import AsyncPersistenceProtocol
from polyfactory.factories.sqlalchemy_factory import SQLAASyncPersistence, SQLAlchemyFactory
from polyfactory.fields import Use
from sqlalchemy.ext.asyncio import AsyncSession

T = TypeVar("T")


class CustomSQLAASyncPersistence(SQLAASyncPersistence[Any]):
    async def update(self, data: T) -> T:
        merged_data = await self.session.merge(data)
        await self._flush_or_commit(self.session)
        return merged_data

    async def delete(self, data: T) -> None:
        await self.session.delete(data)
        await self._flush_or_commit(self.session)


class BaseSQLAlchemyFactory(SQLAlchemyFactory[Any]):
    __is_base_factory__ = True
    __async_persistence__ = CustomSQLAASyncPersistence
    __set_primary_key__ = False
    _counter = count(1)

    @classmethod
    def _get_async_persistence(cls) -> AsyncPersistenceProtocol[T]:
        if cls.__async_session__ is not None:
            session = cls.__async_session__() if callable(cls.__async_session__) else cls.__async_session__
            return CustomSQLAASyncPersistence(session, persistence_method=cls.__persistence_method__)
        return super()._get_async_persistence()

    @classmethod
    async def create(cls, session: AsyncSession, **kwargs: Any):
        cls.__async_session__ = session
        return await cls.create_async(**kwargs)

    @classmethod
    async def update(cls, session: AsyncSession, data: T) -> T:
        cls.__async_session__ = session
        return await cls._get_async_persistence().update(data=data)  # type: ignore[attr-defined]

    @classmethod
    async def delete(cls, session: AsyncSession, data: T) -> None:
        cls.__async_session__ = session
        return await cls._get_async_persistence().delete(data=data)  # type: ignore[attr-defined]


class TargetRoleFactory(BaseSQLAlchemyFactory):
    __model__ = TargetRole

    role_key = Use(lambda: f"role-{next(TargetRoleFactory._counter)}")
    is_deleted: bool = False
    created_at: datetime = datetime.now(timezone.utc)


class AgentIdentityFactory(BaseSQLAlchemyFactory):
    __model__ = AgentIdentity

    agent_label = Use(lambda: f"agent-{next(AgentIdentityFactory._counter)}")
    is_deleted: bool = False
    created_at: datetime = datetime.now(timezone.utc)
    role_assignments: list[AgentIdentityRole] = []


class AgentIdentityRoleFactory(BaseSQLAlchemyFactory):
    __model__ = AgentIdentityRole

    # Disable auto-generation of the bidirectional relationships
    # (agent_identity, target_role). When left to the default, polyfactory
    # generates phantom AgentIdentity/TargetRole instances for these
    # relationship-typed fields, and SQLAlchemy's flush gives the relationship
    # objects precedence over the explicit FK ids (agent_identity_id /
    # target_role_id), silently overwriting them. Tests that pass the
    # relationship objects explicitly still work, since explicit kwargs are
    # applied regardless of this flag.
    __set_relationships__ = False

    agent_identity_id: int
    target_role_id: int
    created_at: datetime = datetime.now(timezone.utc)


class AgentApiTokenFactory(BaseSQLAlchemyFactory):
    __model__ = AgentApiToken

    token_hash = Use(lambda: hashlib.sha256(f"raw-token-{next(AgentApiTokenFactory._counter)}".encode()).hexdigest())
    is_active: bool = True
    created_at: datetime = datetime.now(timezone.utc)


class InboundWebhookTokenFactory(BaseSQLAlchemyFactory):
    __model__ = InboundWebhookToken

    token_hash = Use(
        lambda: hashlib.sha256(f"inbound-token-{next(InboundWebhookTokenFactory._counter)}".encode()).hexdigest()
    )
    is_active: bool = True
    created_at: datetime = datetime.now(timezone.utc)
    last_used_at: datetime | None = None
    revoked_at: datetime | None = None


class HandoffJobFactory(BaseSQLAlchemyFactory):
    __model__ = HandoffJob

    parent_job_id: int | None = None
    summary = Use(lambda: f"handoff-summary-{next(HandoffJobFactory._counter)}")
    context_payload = Use(lambda: {"source": "factory", "version": 1})
    status: JobStatusEnum = JobStatusEnum.PUBLISHED
    priority: int = JobPriorityEnum.NORMAL.value
    assignee_agent_id: int | None = None
    # source_requester_type must stay consistent with source_agent_id (DB
    # constraint chk_source_requester_consistency): AGENT when a source agent
    # is set, WEBHOOK when source_agent_id is None. The factory auto-generates
    # a non-null source_agent_id, so AGENT is the consistent default; tests
    # that pass source_agent_id=None must explicitly set WEBHOOK.
    source_requester_type: SourceRequesterTypeEnum = SourceRequesterTypeEnum.AGENT
    constraints: list[str] = []
    routing_rules: list[Any] | None = None
    retry_count: int = 0
    max_retries: int = 3
    failure_reason: str | None = None
    blocked_reason: str | None = None
    unblock_reason: str | None = None
    published_at: datetime = datetime.now(timezone.utc)
    started_at: datetime | None = None
    completed_at: datetime | None = None
    failed_at: datetime | None = None
    blocked_at: datetime | None = None
    unblocked_at: datetime | None = None
    cancelled_at: datetime | None = None
    expires_at: datetime | None = None
    created_at: datetime = datetime.now(timezone.utc)
    updated_at: datetime = datetime.now(timezone.utc)


class JobArtifactFactory(BaseSQLAlchemyFactory):
    __model__ = JobArtifact

    artifact_type = Use(lambda: f"artifact-type-{next(JobArtifactFactory._counter)}")
    artifact_uri = Use(lambda: f"s3://artifacts/job/{next(JobArtifactFactory._counter)}")
    artifact_checksum = Use(
        lambda: hashlib.sha256(f"artifact-{next(JobArtifactFactory._counter)}".encode()).hexdigest()
    )
    metadata_json = Use(lambda: {"source": "factory", "version": 1})
    created_at: datetime = datetime.now(timezone.utc)


class JobEventFactory(BaseSQLAlchemyFactory):
    __model__ = JobEvent

    event_type = Use(lambda: f"event-type-{next(JobEventFactory._counter)}")
    current_status: JobStatusEnum = JobStatusEnum.IN_PROGRESS
    actor_agent_id: int | None = None
    payload_json = Use(lambda: {"source": "factory", "version": 1})
    created_at: datetime = datetime.now(timezone.utc)


class JobDependencyFactory(BaseSQLAlchemyFactory):
    __model__ = JobDependency

    # Disable auto-generation of the bidirectional relationships
    # (upstream_job, downstream_job). When left to the default, polyfactory
    # generates phantom HandoffJob instances for these relationship-typed
    # fields, and SQLAlchemy's flush gives the relationship objects precedence
    # over the explicit FK ids (upstream_job_id / downstream_job_id), silently
    # overwriting them. Tests that pass the relationship objects explicitly
    # still work, since explicit kwargs are applied regardless of this flag.
    __set_relationships__ = False

    upstream_job_id: int
    downstream_job_id: int
    dep_type: DependencyTypeEnum = DependencyTypeEnum.BLOCKS
    created_at: datetime = datetime.now(timezone.utc)


class ProfileFactory(BaseSQLAlchemyFactory):
    __model__ = Profile

    is_onboarded: bool = False

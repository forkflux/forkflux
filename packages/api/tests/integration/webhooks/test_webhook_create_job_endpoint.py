import hashlib
from typing import Any

from forkflux_api.jobs.constants import (
    JobEventTypeEnum,
    JobPriorityEnum,
    JobStatusEnum,
    SourceRequesterTypeEnum,
)
from forkflux_api.jobs.models import HandoffJob, JobArtifact, JobEvent
from forkflux_api.webhooks.models import InboundWebhookToken
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from tests.factories import HandoffJobFactory, InboundWebhookTokenFactory, TargetRoleFactory

WEBHOOK_PATH = "/api/v1/webhooks/jobs"


def _build_create_job_payload(*, target_role_key: str, parent_job_id: int | None) -> dict[str, Any]:
    return {
        "parent_job_id": parent_job_id,
        "summary": "Prepare incident handoff package",
        "context_payload": {"ticket_id": "TCK-900", "scope": "incident"},
        "target_role_key": target_role_key,
        "constraints": ["deadline:today"],
        "artifacts": [
            {
                "type": "document",
                "uri": "s3://bucket/job-artifacts/handoff-doc-1.pdf",
                "checksum": "checksum-doc-1",
                "metadata_json": {"mime_type": "application/pdf", "size": 100},
            },
            {
                "type": "trace",
                "uri": "s3://bucket/job-artifacts/handoff-trace-1.json",
                "checksum": None,
                "metadata_json": {"mime_type": "application/json", "size": 200},
            },
        ],
        "priority": JobPriorityEnum.HIGH.value,
    }


async def _create_webhook_token(db_session: AsyncSession, raw_token: str) -> None:
    await InboundWebhookTokenFactory.create(
        db_session,
        token_hash=hashlib.sha256(raw_token.encode()).hexdigest(),
        is_active=True,
    )


async def test_webhook_create_job_returns_201_and_persists_webhook_sourced_job(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    raw_token = "valid-webhook-create-job-token"
    await _create_webhook_token(db_session, raw_token)
    target_role = await TargetRoleFactory.create(
        db_session,
        role_key="webhook-create-job-target-role",
        role_label="Webhook create job target role",
    )
    parent_job = await HandoffJobFactory.create(
        db_session,
        target_role_id=target_role.id,
        source_agent_id=None,
        source_requester_type=SourceRequesterTypeEnum.WEBHOOK,
    )
    payload = _build_create_job_payload(target_role_key=target_role.role_key, parent_job_id=parent_job.id)

    response = await client.post(
        WEBHOOK_PATH,
        headers={"Authorization": f"Bearer {raw_token}"},
        json=payload,
    )

    assert response.status_code == 201
    body = response.json()
    assert set(body.keys()) == {"job_id"}
    job_id = body["job_id"]
    assert isinstance(job_id, int)

    created_job = await db_session.get(HandoffJob, job_id)

    assert created_job is not None
    assert created_job.parent_job_id == parent_job.id
    assert created_job.summary == payload["summary"]
    assert created_job.context_payload == payload["context_payload"]
    assert created_job.priority == JobPriorityEnum.HIGH.value
    assert created_job.status == JobStatusEnum.PUBLISHED
    # A webhook-created job has no source agent identity.
    assert created_job.source_agent_id is None
    assert created_job.source_requester_type == SourceRequesterTypeEnum.WEBHOOK
    assert created_job.target_role_id == target_role.id
    assert created_job.assignee_agent_id is None
    assert created_job.constraints == payload["constraints"]
    assert created_job.failure_reason is None
    assert created_job.started_at is None
    assert created_job.completed_at is None
    assert created_job.failed_at is None
    assert created_job.cancelled_at is None
    assert created_job.expires_at is None
    assert created_job.published_at is not None
    assert created_job.created_at is not None
    assert created_job.updated_at is not None

    artifact_rows = await db_session.execute(
        select(JobArtifact).where(JobArtifact.job_id == job_id).order_by(JobArtifact.id.asc())
    )
    created_artifacts = list(artifact_rows.scalars())

    assert len(created_artifacts) == 2
    assert created_artifacts[0].artifact_type == payload["artifacts"][0]["type"]
    assert created_artifacts[0].artifact_uri == payload["artifacts"][0]["uri"]
    assert created_artifacts[0].artifact_checksum == payload["artifacts"][0]["checksum"]
    assert created_artifacts[0].metadata_json == payload["artifacts"][0]["metadata_json"]
    assert created_artifacts[1].artifact_type == payload["artifacts"][1]["type"]
    assert created_artifacts[1].artifact_uri == payload["artifacts"][1]["uri"]
    assert created_artifacts[1].artifact_checksum == payload["artifacts"][1]["checksum"]
    assert created_artifacts[1].metadata_json == payload["artifacts"][1]["metadata_json"]

    event_rows = await db_session.execute(select(JobEvent).where(JobEvent.job_id == job_id).order_by(JobEvent.id.asc()))
    created_events = list(event_rows.scalars())

    assert len(created_events) == 1
    assert created_events[0].event_type == JobEventTypeEnum.TASK_PUBLISHED.value
    assert created_events[0].current_status == JobStatusEnum.PUBLISHED
    assert created_events[0].actor_agent_id is None
    assert created_events[0].payload_json == {
        "priority": payload["priority"],
        "target_role_id": target_role.id,
        "artifact_count": len(payload["artifacts"]),
        "blocked_by": [],
    }


async def test_webhook_create_job_returns_403_when_bearer_token_is_missing(client: AsyncClient) -> None:
    payload = _build_create_job_payload(target_role_key="role-missing-auth", parent_job_id=None)

    response = await client.post(WEBHOOK_PATH, json=payload)

    assert response.status_code == 403
    assert response.json() == {"detail": "Not authenticated"}


async def test_webhook_create_job_returns_401_for_invalid_bearer_token(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    valid_raw_token = "some-other-valid-webhook-token"
    await _create_webhook_token(db_session, valid_raw_token)
    payload = _build_create_job_payload(target_role_key="any-target-role", parent_job_id=None)

    response = await client.post(
        WEBHOOK_PATH,
        headers={"Authorization": "Bearer invalid-token"},
        json=payload,
    )

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid or expired token"}
    assert response.headers["www-authenticate"] == "Bearer"


async def test_webhook_create_job_returns_422_when_parent_job_id_is_invalid(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    raw_token = "valid-webhook-parent-validation-token"
    await _create_webhook_token(db_session, raw_token)
    target_role = await TargetRoleFactory.create(
        db_session,
        role_key="webhook-parent-validation-target-role",
        role_label="Webhook parent validation target role",
    )
    payload = _build_create_job_payload(target_role_key=target_role.role_key, parent_job_id=999_999)

    response = await client.post(
        WEBHOOK_PATH,
        headers={"Authorization": f"Bearer {raw_token}"},
        json=payload,
    )

    assert response.status_code == 422
    assert response.json() == {
        "detail": [
            {
                "loc": ["body", "parent_job_id"],
                "msg": "Parent job is invalid.",
                "type": "parent_job.invalid",
                "input": 999_999,
                "ctx": {},
            }
        ]
    }


async def test_webhook_create_job_returns_422_when_target_role_key_is_invalid(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    raw_token = "valid-webhook-target-role-validation-token"
    await _create_webhook_token(db_session, raw_token)
    payload = _build_create_job_payload(target_role_key="missing-role-key", parent_job_id=None)

    response = await client.post(
        WEBHOOK_PATH,
        headers={"Authorization": f"Bearer {raw_token}"},
        json=payload,
    )

    assert response.status_code == 422
    assert response.json() == {
        "detail": [
            {
                "loc": ["body", "target_role_key"],
                "msg": "Target role is invalid: Available roles: none.",
                "type": "target_role.invalid",
                "input": "missing-role-key",
                "ctx": {},
            }
        ]
    }


async def test_webhook_create_job_returns_422_when_blocked_by_references_missing_jobs(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    raw_token = "valid-webhook-blocked-by-validation-token"
    await _create_webhook_token(db_session, raw_token)
    target_role = await TargetRoleFactory.create(
        db_session,
        role_key="webhook-blocked-by-validation-target-role",
        role_label="Webhook blocked-by validation target role",
    )
    payload = _build_create_job_payload(target_role_key=target_role.role_key, parent_job_id=None)
    payload["blocked_by"] = [999_998, 999_999]

    response = await client.post(
        WEBHOOK_PATH,
        headers={"Authorization": f"Bearer {raw_token}"},
        json=payload,
    )

    assert response.status_code == 422
    assert response.json() == {
        "detail": [
            {
                "loc": ["body", "blocked_by"],
                "msg": "Blocked-by job is invalid.",
                "type": "blocked_by_job.invalid",
                "input": 999_998,
                "ctx": {},
            }
        ]
    }


async def test_webhook_create_job_returns_422_when_routing_rule_target_role_does_not_exist(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    raw_token = "valid-webhook-routing-rule-validation-token"
    await _create_webhook_token(db_session, raw_token)
    target_role = await TargetRoleFactory.create(
        db_session,
        role_key="webhook-routing-rule-validation-target-role",
        role_label="Webhook routing rule validation target role",
    )
    payload = _build_create_job_payload(target_role_key=target_role.role_key, parent_job_id=None)
    payload["routing_rules"] = [
        {
            "target_role_key": "missing-routing-role",
            "summary": "Route to missing role",
            "context_payload": {},
            "constraints": [],
            "priority": JobPriorityEnum.NORMAL.value,
            "artifacts": [],
        }
    ]

    response = await client.post(
        WEBHOOK_PATH,
        headers={"Authorization": f"Bearer {raw_token}"},
        json=payload,
    )

    assert response.status_code == 422
    assert response.json() == {
        "detail": [
            {
                "loc": ["body", "target_role_key"],
                "msg": "Routing rule is invalid: Routing rule target role 'missing-routing-role' does not exist",
                "type": "routing_rule.invalid",
                "input": "missing-routing-role",
                "ctx": {},
            }
        ]
    }


async def test_webhook_create_job_returns_422_when_routing_rules_exceed_max_length(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    raw_token = "valid-webhook-routing-rules-max-length-token"
    await _create_webhook_token(db_session, raw_token)
    target_role = await TargetRoleFactory.create(
        db_session,
        role_key="webhook-routing-rules-max-length-target-role",
        role_label="Webhook routing rules max length target role",
    )
    payload = _build_create_job_payload(target_role_key=target_role.role_key, parent_job_id=None)
    payload["routing_rules"] = [
        {
            "target_role_key": target_role.role_key,
            "summary": f"Route rule {i}",
            "context_payload": {},
            "constraints": [],
            "priority": JobPriorityEnum.NORMAL.value,
            "artifacts": [],
        }
        for i in range(11)
    ]

    response = await client.post(
        WEBHOOK_PATH,
        headers={"Authorization": f"Bearer {raw_token}"},
        json=payload,
    )

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail, "expected at least one validation error"
    assert all(error["loc"] == ["body", "routing_rules"] for error in detail)
    assert all(error["type"] == "too_long" for error in detail)


async def test_webhook_create_job_with_unmet_blockers_creates_pending_job(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    raw_token = "valid-webhook-blocked-by-token"
    await _create_webhook_token(db_session, raw_token)
    target_role = await TargetRoleFactory.create(
        db_session,
        role_key="webhook-blocked-by-target-role",
        role_label="Webhook blocked-by target role",
    )
    upstream_job = await HandoffJobFactory.create(
        db_session,
        target_role_id=target_role.id,
        status=JobStatusEnum.IN_PROGRESS,
        source_agent_id=None,
        source_requester_type=SourceRequesterTypeEnum.WEBHOOK,
    )
    payload = _build_create_job_payload(target_role_key=target_role.role_key, parent_job_id=None)
    payload["blocked_by"] = [upstream_job.id]

    response = await client.post(
        WEBHOOK_PATH,
        headers={"Authorization": f"Bearer {raw_token}"},
        json=payload,
    )

    assert response.status_code == 201
    job_id = response.json()["job_id"]

    created_job = await db_session.get(HandoffJob, job_id)
    assert created_job is not None
    assert created_job.status == JobStatusEnum.PENDING
    assert created_job.published_at is None
    assert created_job.source_agent_id is None
    assert created_job.source_requester_type == SourceRequesterTypeEnum.WEBHOOK

    event_rows = await db_session.execute(select(JobEvent).where(JobEvent.job_id == job_id).order_by(JobEvent.id.asc()))
    created_events = list(event_rows.scalars())

    assert len(created_events) == 1
    assert created_events[0].event_type == JobEventTypeEnum.TASK_PENDING.value
    assert created_events[0].current_status == JobStatusEnum.PENDING
    assert created_events[0].actor_agent_id is None
    assert created_events[0].payload_json == {
        "priority": payload["priority"],
        "target_role_id": target_role.id,
        "artifact_count": len(payload["artifacts"]),
        "blocked_by": [upstream_job.id],
    }


async def test_webhook_create_job_updates_token_last_used_at(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    raw_token = "valid-webhook-last-used-token"
    await _create_webhook_token(db_session, raw_token)
    target_role = await TargetRoleFactory.create(
        db_session,
        role_key="webhook-last-used-target-role",
        role_label="Webhook last used target role",
    )
    payload = _build_create_job_payload(target_role_key=target_role.role_key, parent_job_id=None)

    response = await client.post(
        WEBHOOK_PATH,
        headers={"Authorization": f"Bearer {raw_token}"},
        json=payload,
    )

    assert response.status_code == 201

    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
    result = await db_session.execute(
        select(InboundWebhookToken)
        .where(InboundWebhookToken.token_hash == token_hash)
        .execution_options(populate_existing=True)
    )
    token = result.scalar_one()

    assert token.last_used_at is not None

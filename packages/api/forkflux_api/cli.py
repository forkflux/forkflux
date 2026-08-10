import asyncio
import logging
import os
import pathlib
import subprocess
import sys
from functools import wraps
from uuid import uuid4

import httpx
import structlog
import typer
import uvicorn
from alembic import command
from alembic.config import Config
from rich.console import Console
from rich.table import Table

from forkflux_api.agents.models import AgentIdentity, TargetRole

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from sqlalchemy.ext.asyncio import AsyncSession

from forkflux_api.agents.dto import AgentApiTokenCreate, AgentIdentityCreate, AgentIdentityRoleAssign, TargetRoleCreate
from forkflux_api.agents.exceptions import (
    AgentApiTokenConflictError,
    AgentIdentityConflictError,
    AgentIdentityNotFoundError,
    AgentIdentityRoleConflictError,
    TargetRoleConflictError,
)
from forkflux_api.agents.repositories import (
    AgentApiTokenRepository,
    AgentIdentityRepository,
    AgentIdentityRoleRepository,
    TargetRoleRepository,
)
from forkflux_api.agents.services import (
    AgentApiTokenService,
    AgentIdentityRoleService,
    AgentIdentityService,
    TargetRoleService,
)
from forkflux_api.constants import CLIScopeEnum
from forkflux_api.database import session_manager
from forkflux_api.jobs.constants import JobStatusEnum
from forkflux_api.jobs.exceptions import HandoffJobConflictError, HandoffJobNotFoundError
from forkflux_api.jobs.repositories import (
    HandoffJobRepository,
    JobArtifactRepository,
    JobDependencyRepository,
    JobEventRepository,
)
from forkflux_api.jobs.services import HandoffJobService

app = typer.Typer(help="ForkFlux Management CLI")
console = Console()

_CLI_LOGGING_CONFIGURED = False

agents_role_app = typer.Typer(help="Agents role management")
agent_app = typer.Typer(help="Agents management")
job_app = typer.Typer(help="Jobs management")

app.add_typer(agents_role_app, name="agents-role")
app.add_typer(agent_app, name="agent")
app.add_typer(job_app, name="job")

_FIXTURE_ROLES: list[tuple[str, str]] = [
    ("developer", "Developer"),
    ("qa", "QA"),
]

_FIXTURE_AGENTS: list[tuple[str, str]] = [
    ("agent-1", "developer"),
    ("agent-2", "qa"),
]


def _format_minutes(value: float | None) -> str:
    if value is None:
        return "-"

    return f"{value:.2f}"


def _format_duration(value: float | None) -> str:
    if value is None:
        return "-"

    rounded_minutes = round(value)
    if rounded_minutes < 60:
        return f"{rounded_minutes}m"

    hours, minutes = divmod(rounded_minutes, 60)
    if minutes == 0:
        return f"{hours}h"

    return f"{hours}h {minutes}m"


def _configure_cli_logging() -> None:
    """Suppress INFO logs for CLI-invoked services, keep WARNING/ERROR visible."""
    global _CLI_LOGGING_CONFIGURED

    if _CLI_LOGGING_CONFIGURED:
        return

    logging.basicConfig(level=logging.WARNING, force=True)
    structlog.configure(wrapper_class=structlog.make_filtering_bound_logger(logging.WARNING))

    _CLI_LOGGING_CONFIGURED = True


async def _add_agent(
    agent_label: str,
    trace_id: str,
    *,
    session: AsyncSession | None = None,
) -> tuple[AgentIdentity, str] | None:
    async def _create(s: AsyncSession) -> tuple[AgentIdentity, str] | None:
        try:
            agent_repo = AgentIdentityRepository(session=s, trace_id=trace_id)
            agent_dto = AgentIdentityCreate(agent_label=agent_label)
            new_agent = await AgentIdentityService(
                agent_identity_repo=agent_repo,
                trace_id=trace_id,
            ).create_agent(dto=agent_dto)
            console.print(f"Agent {new_agent.agent_label} created successfully")
        except AgentIdentityConflictError:
            console.print("Can't create a new agent", style="bold red")
            return None

        try:
            token_repo = AgentApiTokenRepository(session=s, trace_id=trace_id)
            token_dto = AgentApiTokenCreate(agent_id=new_agent.id)
            new_token = await AgentApiTokenService(agent_api_token_repo=token_repo, trace_id=trace_id).create_token(
                dto=token_dto
            )
            console.print(f"API key {new_token} for agent {new_agent.agent_label} created successfully")
        except AgentApiTokenConflictError:
            console.print("Can't create a new API key", style="bold red")
            return None

        return new_agent, new_token

    if session is not None:
        return await _create(session)
    async with session_manager() as s:
        return await _create(s)


async def _create_fixture_role(
    session: AsyncSession,
    trace_id: str,
    role_key: str,
    role_label: str,
) -> TargetRole:
    repo = TargetRoleRepository(session=session, trace_id=trace_id)
    dto = TargetRoleCreate(role_key=role_key, role_label=role_label)
    try:
        return await TargetRoleService(target_role_repo=repo, trace_id=trace_id).create_role(dto=dto)
    except TargetRoleConflictError:
        console.print(f"Role with key '{role_key}' already exists", style="bold red")
        raise typer.Exit(code=1)


async def _assign_fixture_role(
    service: AgentIdentityRoleService,
    agent_id: int,
    role_id: int,
    role_key: str,
) -> None:
    try:
        await service.assign_role(AgentIdentityRoleAssign(agent_identity_id=agent_id, target_role_id=role_id))
        console.print(f"Role {role_key} assigned to agent {agent_id}")
    except AgentIdentityRoleConflictError:
        console.print(f"Role {role_key} is already assigned to agent {agent_id}", style="bold red")
        raise typer.Exit(code=1)


async def _apply_fixtures() -> tuple[str, str]:
    _configure_cli_logging()
    trace_id = str(uuid4())

    async with session_manager() as session:
        console.print(f"Adding {len(_FIXTURE_ROLES)} roles")
        roles: dict[str, TargetRole] = {}
        for role_key, role_label in _FIXTURE_ROLES:
            roles[role_key] = await _create_fixture_role(
                session=session,
                trace_id=trace_id,
                role_key=role_key,
                role_label=role_label,
            )

        console.print(f"Adding {len(_FIXTURE_AGENTS)} agents")
        tokens: list[str] = []
        agent_ids: dict[str, int] = {}
        for agent_label, role_key in _FIXTURE_AGENTS:
            result = await _add_agent(agent_label=agent_label, trace_id=trace_id, session=session)
            if result is None:
                console.print(f"Failed to create API key for {agent_label} ({role_key})", style="bold red")
                raise typer.Exit(code=1)
            agent, token = result
            agent_ids[agent_label] = agent.id
            tokens.append(token)

        console.print("Assigning roles to agents")
        agent_role_repo = AgentIdentityRoleRepository(session=session, trace_id=trace_id)
        service = AgentIdentityRoleService(
            agent_identity_role_repo=agent_role_repo,
            trace_id=trace_id,
        )
        for agent_label, role_key in _FIXTURE_AGENTS:
            role = roles[role_key]
            await _assign_fixture_role(
                service=service,
                agent_id=agent_ids[agent_label],
                role_id=role.id,
                role_key=role_key,
            )

    return tokens[0], tokens[1]


def _check_cli_version(command_name: str) -> bool:
    try:
        subprocess.run([command_name, "--version"], capture_output=True, text=True, check=True)  # noqa: S603
        return True
    except FileNotFoundError, subprocess.CalledProcessError:
        return False


def _download_recursive(
    client: httpx.Client, owner: str, repo: str, github_path: str, local_path: pathlib.Path
) -> None:
    api_url = f"https://api.github.com/repos/{owner}/{repo}/contents/{github_path}"

    response = client.get(api_url)
    response.raise_for_status()
    items = response.json()

    for item in items:
        if item["type"] == "file":
            file_response = client.get(item["download_url"])
            file_response.raise_for_status()

            target_file_path = local_path / item["name"]
            target_file_path.write_bytes(file_response.content)

        elif item["type"] == "dir":
            new_local_path = local_path / item["name"]
            new_local_path.mkdir(parents=True, exist_ok=True)

            _download_recursive(client, owner, repo, item["path"], new_local_path)


def _download_github_folder(owner: str, repo: str, folder_path: str, save_dir: str, scope: CLIScopeEnum) -> bool:
    if scope == CLIScopeEnum.user:
        local_root = pathlib.Path.home() / save_dir
    else:
        local_root = pathlib.Path(save_dir)
    local_root.mkdir(parents=True, exist_ok=True)

    with httpx.Client() as client:
        try:
            _download_recursive(client, owner, repo, folder_path, local_root)
            return True

        except Exception:
            return False


def _add_mcp_server(cli_name: str, token: str, role_name: str, scope: CLIScopeEnum) -> None:
    cli_display_name = cli_name.capitalize()

    console.print(f"Adding MCP server to the {cli_display_name} CLI with {role_name} token (scope: {scope.value})...")
    subprocess.run(  # noqa: S603
        [
            cli_name,
            "mcp",
            "add",
            "ff",
            "--scope",
            scope.value,
            "--env",
            f"FORKFLUX_API_KEY={token}",
            "--",
            "uvx",
            "forkflux-mcp",
        ],  # noqa: S607
        check=True,
    )
    console.print(f"{cli_display_name} CLI is connected to the ForkFlux bus as a {role_name}", style="green")


def _apply_migrations(db_scope: CLIScopeEnum | None) -> None:
    console.print("Apply database migrations")
    current_dir = os.path.dirname(__file__)
    alembic_cfg = Config(toml_file="../pyproject.toml", attributes={"db_scope": db_scope if db_scope else None})
    alembic_cfg.set_main_option("script_location", os.path.join(current_dir, "migrations"))
    command.upgrade(alembic_cfg, "head")


@app.command(help="Run the server")
def serve(host: str = "0.0.0.0", port: int = 8000) -> None:  # noqa: S104
    _apply_migrations(db_scope=None)

    console.print("Starting server...", style="bold green")
    uvicorn.run(
        "forkflux_api.main:app",
        host=host,
        port=port,
        forwarded_allow_ips="*",
        workers=2,
        loop="none" if sys.platform == "win32" else "auto",
    )


@app.command(help="Initialize the database")
def init() -> None:
    _apply_migrations(db_scope=None)


@app.command(help="Show handoff statistics snapshot", deprecated=True)
@lambda f: wraps(f)(lambda *a, **kw: asyncio.run(f(*a, **kw)))
async def stats(
    window_hours: int = typer.Option(24, min=1, help="Metrics window in hours"),
    stuck_minutes: int = typer.Option(60, min=1, help="Stuck-job threshold in minutes"),
    verbose: bool = typer.Option(False, "--verbose", help="Show legacy all-time status counters"),
) -> None:
    _configure_cli_logging()
    trace_id = str(uuid4())

    async with session_manager() as session:
        handoff_job_repo = HandoffJobRepository(session=session, trace_id=trace_id)
        job_artifact_repo = JobArtifactRepository(session=session, trace_id=trace_id)
        job_event_repo = JobEventRepository(session=session, trace_id=trace_id)
        job_dependency_repo = JobDependencyRepository(session=session, trace_id=trace_id)
        stats_data = await HandoffJobService(
            handoff_job_repo=handoff_job_repo,
            job_artifact_repo=job_artifact_repo,
            job_event_repo=job_event_repo,
            job_dependency_repo=job_dependency_repo,
            trace_id=trace_id,
        ).stats(window_hours=window_hours, stuck_minutes=stuck_minutes)

    console.print(f"📊 ForkFlux Metrics (Last {stats_data.window_hours}h)")
    console.print()

    pipeline_health_table = Table("[ Pipeline Health ]", "Value")
    pipeline_health_table.add_row("Total jobs", str(stats_data.total_jobs))
    pipeline_health_table.add_row("Completion rate", f"{stats_data.completion_rate * 100:.2f}%")
    pipeline_health_table.add_row("Failure rate", f"{stats_data.failure_rate * 100:.2f}%")
    pipeline_health_table.add_row("Blocked rate", f"{stats_data.blocked_rate * 100:.2f}%")
    pipeline_health_table.add_row("Active agents", str(stats_data.active_agents))
    console.print(pipeline_health_table)

    workflow_impact_table = Table("[ Workflow Impact ]", "Value")
    workflow_impact_table.add_row("Total handoffs", str(stats_data.total_handoffs))
    workflow_impact_table.add_row(
        "Estimated time saved", _format_duration(float(stats_data.estimated_time_saved_minutes))
    )
    console.print(workflow_impact_table)

    latency_table = Table("[ Latency (p50 / p90) ]", "Value")
    latency_table.add_row(
        "Time to resolution",
        f"{_format_duration(stats_data.p50_time_to_resolution_minutes)} / "
        f"{_format_duration(stats_data.p90_time_to_resolution_minutes)}",
    )
    console.print(latency_table)

    queue_snapshot_table = Table("[ Active Queue Snapshot ]", "Value")

    bottleneck_suffix = ""
    if stats_data.waiting_jobs_by_role:
        role_key, role_count = stats_data.waiting_jobs_by_role[0]
        bottleneck_suffix = f"  (Bottleneck: {role_key} - {role_count} jobs)"

    queue_snapshot_table.add_row(
        "Published (waiting)",
        f"{stats_data.queue_status_counts[JobStatusEnum.PUBLISHED]}{bottleneck_suffix}",
    )
    queue_snapshot_table.add_row("In Progress", str(stats_data.queue_status_counts[JobStatusEnum.IN_PROGRESS]))
    queue_snapshot_table.add_row("Blocked", str(stats_data.queue_status_counts[JobStatusEnum.BLOCKED]))
    queue_snapshot_table.add_row(
        f"⚠️ Stuck (>{stats_data.stuck_minutes}m)",
        str(stats_data.stuck_jobs),
    )
    console.print(queue_snapshot_table)

    if verbose:
        console.print()
        legacy_table = Table("[ Historical (All-time Status Counters) ]", "Value")
        for status in JobStatusEnum:
            legacy_table.add_row(f"Status {status.value}", str(stats_data.all_time_status_counts[status]))
        console.print(legacy_table)


@app.command(help="Initialize the database, add some example data, add skills and MCP server")
def quickstart(
    scope: CLIScopeEnum = typer.Option(
        CLIScopeEnum.local, "--scope", "-s", help="Configuration scope for MCP servers and skills"
    ),
) -> None:
    is_codex_installed = _check_cli_version("codex")
    is_claude_installed = _check_cli_version("claude")
    is_opencode_installed = _check_cli_version("opencode")
    is_hermes_installed = _check_cli_version("hermes")

    installed_clis = []
    if is_codex_installed:
        installed_clis.append("codex")
    if is_claude_installed:
        installed_clis.append("claude")
    if is_opencode_installed:
        installed_clis.append("opencode")
    if is_hermes_installed:
        installed_clis.append("hermes")

    if len(installed_clis) < 2:
        console.print(
            "Codex, Claude Code, OpenCode, or Hermes are not installed, please install two of them first",
            style="bold red",
        )
        return

    _apply_migrations(db_scope=scope)
    developer_token, qa_token = asyncio.run(_apply_fixtures())

    console.print(f"Installing skills (scope: {scope.value})...")
    if "codex" in installed_clis or "opencode" in installed_clis:
        is_agents_skills_downloaded = _download_github_folder("forkflux", "forkflux", "skills", ".agents/skills", scope)
        if not is_agents_skills_downloaded:
            console.print("Failed to install skills for Codex/OpenCode", style="bold red")
    if "claude" in installed_clis:
        is_claude_skills_downloaded = _download_github_folder("forkflux", "forkflux", "skills", ".claude/skills", scope)
        if not is_claude_skills_downloaded:
            console.print("Failed to install skills for Claude", style="bold red")
    if "hermes" in installed_clis:
        # FIXME: `hermes` doesn't support scope yet
        subprocess.run(  # noqa: S603
            ["hermes", "skills", "tap", "add", "forkflux/forkflux"],  # noqa: S607
            check=True,
        )
        subprocess.run(  # noqa: S603
            ["hermes", "skills", "install", "forkflux/forkflux/forkflux-receiver", "--force"],  # noqa: S607
            check=True,
        )
        subprocess.run(  # noqa: S603
            ["hermes", "skills", "install", "forkflux/forkflux/forkflux-sender", "--force"],  # noqa: S607
            check=True,
        )

    _add_mcp_server(installed_clis[0], developer_token, "Developer", scope)
    _add_mcp_server(installed_clis[1], qa_token, "QA", scope)

    console.print("Everything for handoff is ready.")
    console.print("Only one step left! Run the server with:")
    console.print("uvx --from forkflux-api forkflux serve", style="bold green")


@job_app.command("change-status", deprecated=True)
@lambda f: wraps(f)(lambda *a, **kw: asyncio.run(f(*a, **kw)))
async def change_job_status(
    job_id: int,
    status: JobStatusEnum,
    agent_id: int,
    failure_reason: str | None = None,
    blocked_reason: str | None = None,
    unblock_reason: str | None = None,
) -> None:
    _configure_cli_logging()
    trace_id = str(uuid4())

    async with session_manager() as session:
        try:
            agent_repo = AgentIdentityRepository(session=session, trace_id=trace_id)
            agent = await AgentIdentityService(
                agent_identity_repo=agent_repo,
                trace_id=trace_id,
            ).get_by_id(agent_identity_id=agent_id)
        except AgentIdentityNotFoundError:
            console.print(f"Agent with id {agent_id} not found", style="bold red")
            return

        handoff_job_repo = HandoffJobRepository(session=session, trace_id=trace_id)
        job_artifact_repo = JobArtifactRepository(session=session, trace_id=trace_id)
        job_event_repo = JobEventRepository(session=session, trace_id=trace_id)
        job_dependency_repo = JobDependencyRepository(session=session, trace_id=trace_id)

        try:
            await HandoffJobService(
                handoff_job_repo=handoff_job_repo,
                job_artifact_repo=job_artifact_repo,
                job_event_repo=job_event_repo,
                job_dependency_repo=job_dependency_repo,
                trace_id=trace_id,
            ).change_job_status(
                job_id=job_id,
                status=status,
                agent_id=agent.id,
                failure_reason=failure_reason,
                blocked_reason=blocked_reason,
                unblock_reason=unblock_reason,
            )
        except HandoffJobNotFoundError:
            console.print(f"Job with id {job_id} not found", style="bold red")
            return
        except HandoffJobConflictError:
            console.print(f"Cannot change status for job {job_id}", style="bold red")
            return

    console.print(f"Job {job_id} status changed to {status.value} successfully")


if __name__ == "__main__":
    app()

/**
 * Data source interface for ForkFlux jobs.
 *
 * Defines the contract that both the mock (local dev) and API (other
 * environments) data sources implement. Consumers depend on this interface,
 * not on a concrete implementation, so swapping data sources is transparent.
 */

import type {
  Agent,
  CreateAgentResponse,
  CreateAgentTokenResponse,
  CreateInboundWebhookTokenResponse,
  InboundWebhookToken,
  JobDetail,
  JobListMeta,
  JobListQuery,
  JobListResponse,
  Role,
  StatusCount,
  UnblockJobResponse,
  UpdateAgentResponse,
} from '../types/job.ts';

export interface JobDataSource {
  /** Fetch a single page of jobs matching the query. */
  fetchJobs(query: JobListQuery): Promise<JobListResponse>;

  /**
   * Fetch list UI metadata: distinct roles for the role dropdown.
   *
   * Status counts are now sourced from `fetchJobCounts()` (the dedicated
   * `GET /api/v1/ui/jobs/counts` endpoint), so this method focuses on
   * role metadata. The `statuses` field of the returned `JobListMeta` is
   * no longer populated by data sources.
   */
  fetchListMeta(query: JobListQuery): Promise<JobListMeta>;

  /**
   * Fetch global job counts per status from the
   * `GET /api/v1/ui/jobs/counts` endpoint.
   *
   * Returns a `StatusCount[]` (including an `all` total) with all known
   * statuses present — the backend always returns every status initialized
   * to 0. Counts are global (independent of role/search/status filters).
   */
  fetchJobCounts(): Promise<StatusCount[]>;

  /** Fetch a single job detail by id. Returns null when not found. */
  fetchJobDetail(id: number): Promise<JobDetail | null>;

  /**
   * Fetch all available target roles from the
   * `GET /api/v1/ui/agents/roles` endpoint.
   *
   * Returns a `Role[]` with `role_key` and `role_label` for each role.
   * An empty array is a valid response when no roles exist.
   */
  fetchRoles(): Promise<Role[]>;

  /**
   * Fetch all registered agents from the
   * `GET /api/v1/ui/agents` endpoint.
   *
   * Returns an `Agent[]` with `id`, `agent_label`, `created_at`, and `roles`
   * (a list of `AgentRoleSummary` with `role_key` and `role_label`).
   * An empty array is a valid response when no agents exist.
   */
  fetchAgents(): Promise<Agent[]>;

  /**
   * Create a new target role via `POST /api/v1/ui/agents/roles`.
   *
   * Sends `role_key` and `role_label` as JSON body. On success (201)
   * returns the created `Role`. Throws a typed error on 409/422 (duplicate
   * `role_key`) so the UI can display a user-friendly message.
   */
  createRole(roleKey: string, roleLabel: string): Promise<Role>;

  /**
   * Update an existing target role via
   * `PATCH /api/v1/ui/agents/roles/{role_id}`.
   *
   * Sends `role_key` and `role_label` as JSON body. On success (200)
   * returns the updated `Role`. Throws a typed error on 422 — a conflict
   * when `role_key` is already taken by another role, a not-found when
   * `role_id` no longer exists, or a Pydantic validation error — so the
   * UI can display a user-friendly message.
   */
  updateRole(
    roleId: number,
    roleKey: string,
    roleLabel: string,
  ): Promise<Role>;

  /**
   * Delete an existing target role via
   * `DELETE /api/v1/ui/agents/roles/{role_id}`.
   *
   * Performs a soft-delete on the backend. On success (204) resolves to
   * `void` — no response body is returned. Throws a typed error on 422
   * (role not found or already deleted) so the UI can display a
   * user-friendly message.
   */
  deleteRole(roleId: number): Promise<void>;

  /**
   * Create a new agent via `POST /api/v1/ui/agents`.
   *
   * Sends `agent_label` and `target_role_ids` as JSON body.
   * On success (201) returns a `CreateAgentResponse` that includes the
   * one-time `api_token` — this token is only available in this response
   * and cannot be retrieved again. Throws a typed error on 422 (role not
   * found or validation) so the UI can display a user-friendly message.
   */
  createAgent(
    agentLabel: string,
    targetRoleIds: number[],
  ): Promise<CreateAgentResponse>;

  /**
   * Update an existing agent via
   * `PATCH /api/v1/ui/agents/{agent_id}`.
   *
   * Sends `agent_label` and `target_role_ids` as JSON body. On success (200)
   * returns the updated `UpdateAgentResponse`. Throws a typed error on 422 —
   * an agent-not-found when `agent_id` no longer exists, a role-not-found
   * when one of the selected role IDs is invalid, or a Pydantic validation
   * error — so the UI can display a user-friendly message.
   */
  updateAgent(
    agentId: number,
    agentLabel: string,
    targetRoleIds: number[],
  ): Promise<UpdateAgentResponse>;

  /**
   * Delete an existing agent via
   * `DELETE /api/v1/ui/agents/{agent_id}`.
   *
   * Performs a soft-delete on the backend and revokes the agent's API
   * tokens. On success (204) resolves to `void` — no response body is
   * returned. Throws a typed error on 422 (agent not found or already
   * deleted) so the UI can display a user-friendly message.
   */
  deleteAgent(agentId: number): Promise<void>;

  /**
   * Create a new API token for an existing agent via
   * `POST /api/v1/ui/agents/{agent_id}/tokens`.
   *
   * On success (201) returns a `CreateAgentTokenResponse` that includes the
   * one-time `api_token` — this token is only available in this response
   * and cannot be retrieved again. Throws a typed error on 422 (agent not
   * found) so the UI can display a user-friendly message.
   */
  createAgentToken(agentId: number): Promise<CreateAgentTokenResponse>;

  /**
   * Revoke all active API tokens for an existing agent via
   * `DELETE /api/v1/ui/agents/{agent_id}/tokens`.
   *
   * On success (204) resolves to `void` — no response body is returned.
   * Throws a typed error on 422 (agent not found or already deleted) so the
   * UI can display a user-friendly message.
   */
  removeAgentToken(agentId: number): Promise<void>;

  /**
   * Unblock a blocked job by providing an unblock reason.
   *
   * Calls `POST /api/v1/ui/jobs/{id}/unblock`. Throws a typed error on
   * 404 (job not found) or 422 (job is not in BLOCKED status) so the UI
   * can display a user-friendly message.
   */
  unblockJob(id: number, unblockReason: string): Promise<UnblockJobResponse>;

  /**
   * Fetch all active inbound webhook tokens from the
   * `GET /api/v1/ui/webhooks/inbound-tokens` endpoint.
   *
   * Returns an `InboundWebhookToken[]` with `id`, `created_at`, and
   * `last_used_at` for each token. An empty array is a valid response when
   * no tokens exist.
   */
  fetchInboundWebhookTokens(): Promise<InboundWebhookToken[]>;

  /**
   * Create a new inbound webhook token via
   * `POST /api/v1/ui/webhooks/inbound-tokens`.
   *
   * Sends no body. On success (201) returns a
   * `CreateInboundWebhookTokenResponse` that includes the one-time
   * `api_token` — this token is only available in this response and cannot
   * be retrieved again.
   */
  createInboundWebhookToken(): Promise<CreateInboundWebhookTokenResponse>;

  /**
   * Revoke an inbound webhook token via
   * `DELETE /api/v1/ui/webhooks/inbound-tokens/{token_id}`.
   *
   * On success (204) resolves to `void` — no response body is returned.
   * Throws a typed error on 422 (token not found) so the UI can display a
   * user-friendly message.
   */
  revokeInboundWebhookToken(tokenId: number): Promise<void>;

  /** Check whether the user has completed onboarding. */
  getProfile(): Promise<boolean>;

  /** Mark onboarding as complete (or reset it). */
  createProfile(isOnboarded: boolean): Promise<boolean>;
}

import { useEffect, useRef, useState } from 'react'
import { Drawer } from '../../components/Drawer/Drawer'
import { formatDate } from '../../lib/jobs/jobs'
import { jobService } from '@job-service'
import { useRoles } from '../../store/hooks'
import { useAgents } from '../../store/hooks'
import type {
  Agent,
  CreateAgentResponse,
  CreateAgentTokenResponse,
} from '../../types/job'
import './AgentsPage.scss'

export function AgentsPage() {
  // Agents + roles come from the shared store. Roles are reused with
  // RolesPage via the same `rolesSlice`, so switching tabs no longer triggers
  // a duplicate `fetchRoles`.
  const {
    items: agents,
    isLoading,
    error,
    fetch: fetchAgents,
    invalidate,
  } = useAgents()
  const {
    items: roles,
    isLoading: rolesLoading,
    error: rolesError,
    fetch: fetchRoles,
  } = useRoles()

  // Combined loading/error: both datasets are required before the page can
  // render the table or open the create drawer. A roles fetch failure used
  // to be swallowed (indistinguishable from "no roles created yet"); now it
  // is surfaced and the create action stays gated until roles resolve.

  // Create-agent form state (purely page-local UI state — stays here).
  const [createOpen, setCreateOpen] = useState(false)
  const [agentLabel, setAgentLabel] = useState('')
  const [selectedRoleIds, setSelectedRoleIds] = useState<number[]>([])
  const [creating, setCreating] = useState(false)
  const [createError, setCreateError] = useState<string | null>(null)

  // Token success view state
  const [createdAgent, setCreatedAgent] = useState<CreateAgentResponse | null>(
    null,
  )
  const [copied, setCopied] = useState(false)
  const [copyFailed, setCopyFailed] = useState(false)
  const tokenInputRef = useRef<HTMLInputElement>(null)

  // Edit-agent form state (purely page-local UI state — stays here).
  const [editOpen, setEditOpen] = useState(false)
  const [editAgent, setEditAgent] = useState<Agent | null>(null)
  const [editLabel, setEditLabel] = useState('')
  const [editSelectedRoleIds, setEditSelectedRoleIds] = useState<number[]>([])
  const [updating, setUpdating] = useState(false)
  const [editError, setEditError] = useState<string | null>(null)

  // Delete-agent confirmation state (purely page-local UI state — stays here).
  const [deleteOpen, setDeleteOpen] = useState(false)
  const [deleteTarget, setDeleteTarget] = useState<Agent | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState<string | null>(null)

  // Revoke-token confirmation state (purely page-local UI state — stays here).
  const [revokeOpen, setRevokeOpen] = useState(false)
  const [revokeTarget, setRevokeTarget] = useState<Agent | null>(null)
  const [revoking, setRevoking] = useState(false)
  const [revokeError, setRevokeError] = useState<string | null>(null)

  // New-token drawer state (purely page-local UI state — stays here).
  const [tokenOpen, setTokenOpen] = useState(false)
  const [tokenAgent, setTokenAgent] = useState<Agent | null>(null)
  const [tokenGenerating, setTokenGenerating] = useState(false)
  const [tokenError, setTokenError] = useState<string | null>(null)
  const [createdToken, setCreatedToken] =
    useState<CreateAgentTokenResponse | null>(null)
  const [tokenCopied, setTokenCopied] = useState(false)
  const [tokenCopyFailed, setTokenCopyFailed] = useState(false)
  const newTokenInputRef = useRef<HTMLInputElement>(null)

  // Load agents + roles on mount via the shared store slices. Both slices
  // dedupe concurrent callers and cache fresh results.
  useEffect(() => {
    void fetchAgents()
    void fetchRoles()
  }, [fetchAgents, fetchRoles])

  /** Open the create-agent drawer and reset form state. */
  function openCreateForm() {
    setAgentLabel('')
    setSelectedRoleIds([])
    setCreateError(null)
    setCreatedAgent(null)
    setCopied(false)
    setCopyFailed(false)
    setCreateOpen(true)
  }

  /** Toggle a role ID in the selected set. */
  function toggleRole(roleId: number) {
    setSelectedRoleIds((prev) =>
      prev.includes(roleId)
        ? prev.filter((id) => id !== roleId)
        : [...prev, roleId],
    )
  }

  /**
   * Copy the API token to the clipboard. Falls back to selecting the token
   * input if the clipboard API is unavailable.
   */
  async function handleCopyToken() {
    if (!createdAgent) return
    try {
      await navigator.clipboard.writeText(createdAgent.api_token)
      setCopied(true)
      setCopyFailed(false)
    } catch {
      // Clipboard API may be unavailable (e.g. insecure context). Select
      // the token input so the user can copy manually with Cmd/Ctrl+C,
      // and show fallback guidance.
      setCopied(false)
      setCopyFailed(true)
      tokenInputRef.current?.select()
    }
  }

  /**
   * Submit the create-agent form. Validates that the label is non-empty and
   * at least one role is selected before calling the API. On success,
   * switches the drawer to the token-success view. On error, displays a
   * user-friendly message.
   */
  async function handleCreateSubmit(e: React.FormEvent) {
    e.preventDefault()

    const trimmedLabel = agentLabel.trim()

    if (!trimmedLabel) {
      setCreateError('Please provide an agent label.')
      return
    }
    if (selectedRoleIds.length === 0) {
      setCreateError('Please select at least one role.')
      return
    }

    setCreating(true)
    setCreateError(null)

    try {
      const result = await jobService.createAgent(
        trimmedLabel,
        selectedRoleIds,
      )
      setCreatedAgent(result)
      setCopied(false)
    } catch (err) {
      setCreateError(
        err instanceof Error
          ? err.message
          : 'Failed to create agent. Please try again.',
      )
    } finally {
      setCreating(false)
    }
  }

  /**
   * Close the drawer. If a token was just shown, force-refetch the agents
   * slice so the new agent appears in the table. Reset all form/token state.
   */
  function handleCloseDrawer() {
    setCreateOpen(false)
    if (createdAgent) {
      // Force a refetch bypassing the cache so the just-created agent shows up.
      void fetchAgents(true)
    }
    setCreatedAgent(null)
    setAgentLabel('')
    setSelectedRoleIds([])
    setCreateError(null)
    setCopied(false)
    setCopyFailed(false)
  }

  /**
   * Open the edit-agent drawer, pre-populated with the agent's current
   * label and role selection.
   *
   * The list `Agent` only carries `role_key`/`role_label` summaries (no role
   * IDs), but the update endpoint needs `target_role_ids`. We map each of the
   * agent's `role_key`s to its `id` in the loaded roles list to pre-check the
   * corresponding checkboxes. Any role key with no matching role (e.g. a
   * soft-deleted role) is surfaced as a warning so the user knows it will be
   * dropped on save.
   */
  function openEditForm(agent: Agent) {
    const unresolvedRoleKeys = agent.roles
      .map((r) => r.role_key)
      .filter((key) => !roles.some((role) => role.role_key === key))
    const roleIds = agent.roles
      .map((r) => roles.find((role) => role.role_key === r.role_key)?.id)
      .filter((id): id is number => id !== undefined)
    setEditAgent(agent)
    setEditLabel(agent.agent_label)
    setEditSelectedRoleIds(roleIds)
    setEditError(
      unresolvedRoleKeys.length > 0
        ? `Some agent roles are no longer available: ${unresolvedRoleKeys.join(', ')}. They will be removed if you save.`
        : null,
    )
    setEditOpen(true)
  }

  /** Toggle a role ID in the edit form's selected set. */
  function toggleEditRole(roleId: number) {
    setEditSelectedRoleIds((prev) =>
      prev.includes(roleId)
        ? prev.filter((id) => id !== roleId)
        : [...prev, roleId],
    )
  }

  /**
   * Submit the edit-agent form. Validates that the label is non-empty and at
   * least one role is selected before calling the API. On success, force-
   * refetches the agents slice so the updated agent shows in the table, and
   * closes the drawer. On error, displays a user-friendly message.
   */
  async function handleEditSubmit(e: React.FormEvent) {
    e.preventDefault()

    if (!editAgent) return

    const trimmedLabel = editLabel.trim()

    if (!trimmedLabel) {
      setEditError('Please provide an agent label.')
      return
    }
    if (editSelectedRoleIds.length === 0) {
      setEditError('Please select at least one role.')
      return
    }

    setUpdating(true)
    setEditError(null)

    try {
      await jobService.updateAgent(
        editAgent.id,
        trimmedLabel,
        editSelectedRoleIds,
      )
      // Force a refetch bypassing the cache so the updated agent shows up.
      await fetchAgents(true)
      setEditOpen(false)
      setEditAgent(null)
    } catch (err) {
      setEditError(
        err instanceof Error
          ? err.message
          : 'Failed to update agent. Please try again.',
      )
    } finally {
      setUpdating(false)
    }
  }

  /** Open the delete-confirmation drawer for the given agent. */
  function openDeleteConfirm(agent: Agent) {
    setDeleteTarget(agent)
    setDeleteError(null)
    setDeleteOpen(true)
  }

  /**
   * Confirm the agent deletion. Calls the API to delete the agent, then
   * invalidates the agents cache and refetches so the removed agent
   * disappears from the table. On error, displays a user-friendly message
   * inside the confirmation drawer.
   */
  async function handleDeleteConfirm() {
    if (!deleteTarget) return

    setDeleting(true)
    setDeleteError(null)

    try {
      await jobService.deleteAgent(deleteTarget.id)
      // Invalidate the shared cache + force a refetch so the deleted agent
      // is removed from the table.
      invalidate()
      await fetchAgents(true)
      setDeleteOpen(false)
      setDeleteTarget(null)
    } catch (err) {
      setDeleteError(
        err instanceof Error
          ? err.message
          : 'Failed to delete agent. Please try again.',
      )
    } finally {
      setDeleting(false)
    }
  }

  /** Open the revoke-token confirmation drawer for the given agent. */
  function openRevokeConfirm(agent: Agent) {
    setRevokeTarget(agent)
    setRevokeError(null)
    setRevokeOpen(true)
  }

  /**
   * Confirm the token revocation. Calls the API to revoke all active tokens
   * for the agent, then invalidates the agents cache and refetches so the
   * table reflects the updated state. On error, displays a user-friendly
   * message inside the confirmation drawer.
   */
  async function handleRevokeConfirm() {
    if (!revokeTarget) return

    setRevoking(true)
    setRevokeError(null)

    try {
      await jobService.removeAgentToken(revokeTarget.id)
      // Invalidate the shared cache + force a refetch so the table reflects
      // the revoked-token state.
      invalidate()
      await fetchAgents(true)
      setRevokeOpen(false)
      setRevokeTarget(null)
    } catch (err) {
      setRevokeError(
        err instanceof Error
          ? err.message
          : 'Failed to revoke agent token. Please try again.',
      )
    } finally {
      setRevoking(false)
    }
  }

  /** Open the new-token drawer for the given agent and reset state. */
  function openTokenForm(agent: Agent) {
    setTokenAgent(agent)
    setTokenError(null)
    setCreatedToken(null)
    setTokenCopied(false)
    setTokenCopyFailed(false)
    setTokenOpen(true)
  }

  /**
   * Generate a new API token for the selected agent. On success, switches
   * the drawer to the token-success view. On error, displays a user-friendly
   * message.
   */
  async function handleGenerateToken() {
    if (!tokenAgent) return

    setTokenGenerating(true)
    setTokenError(null)

    try {
      const result = await jobService.createAgentToken(tokenAgent.id)
      setCreatedToken(result)
      setTokenCopied(false)
    } catch (err) {
      setTokenError(
        err instanceof Error
          ? err.message
          : 'Failed to create agent token. Please try again.',
      )
    } finally {
      setTokenGenerating(false)
    }
  }

  /**
   * Copy the generated API token to the clipboard. Falls back to selecting
   * the token input if the clipboard API is unavailable.
   */
  async function handleNewTokenCopy() {
    if (!createdToken) return
    try {
      await navigator.clipboard.writeText(createdToken.api_token)
      setTokenCopied(true)
      setTokenCopyFailed(false)
    } catch {
      // Clipboard API may be unavailable (e.g. insecure context). Select
      // the token input so the user can copy manually with Cmd/Ctrl+C,
      // and show fallback guidance.
      setTokenCopied(false)
      setTokenCopyFailed(true)
      newTokenInputRef.current?.select()
    }
  }

  /** Close the new-token drawer and reset all token state. */
  function handleCloseTokenDrawer() {
    setTokenOpen(false)
    setTokenAgent(null)
    setCreatedToken(null)
    setTokenError(null)
    setTokenCopied(false)
    setTokenCopyFailed(false)
  }

  if (isLoading || rolesLoading) {
    return <div className="ff-agents">Loading agents…</div>
  }

  if (error || rolesError) {
    return (
      <div className="ff-agents ff-agents--error">
        Error: {error ?? rolesError}
      </div>
    )
  }

  return (
    <div className="ff-agents">
      <div className="ff-agents__header">
        <h1>Agents</h1>
        <span className="ff-agents__count">{agents.length} total</span>
        <button
          type="button"
          className="ff-agents__add-btn"
          onClick={openCreateForm}
        >
          + New Agent
        </button>
      </div>

      {agents.length === 0 ? (
        <p className="ff-agents__empty">No agents have been registered yet.</p>
      ) : (
        <div className="ff-agents__table-wrap">
          <table className="ff-agents__table">
            <thead>
              <tr>
                <th className="ff-agents__th">Label</th>
                <th className="ff-agents__th">Roles</th>
                <th className="ff-agents__th">Created</th>
                <th className="ff-agents__th ff-agents__th--actions">
                  Actions
                </th>
              </tr>
            </thead>
            <tbody>
              {agents.map((agent) => (
                <tr key={agent.id} className="ff-agents__row">
                  <td className="ff-agents__td ff-agents__td--mono">
                    {agent.agent_label}
                  </td>
                  <td className="ff-agents__td">
                    {agent.roles.length === 0 ? (
                      <span className="ff-agents__no-roles">—</span>
                    ) : (
                      <div className="ff-agents__badges">
                        {agent.roles.map((role) => (
                          <span
                            key={role.role_key}
                            className="ff-agents__badge"
                          >
                            {role.role_label}
                          </span>
                        ))}
                      </div>
                    )}
                  </td>
                  <td className="ff-agents__td ff-agents__td--muted">
                    {formatDate(agent.created_at)}
                  </td>
                  <td className="ff-agents__td ff-agents__td--actions">
                    <button
                      type="button"
                      className="ff-agents__edit-btn"
                      onClick={() => openTokenForm(agent)}
                      aria-label={`New token for agent ${agent.agent_label}`}
                    >
                      New Token
                    </button>
                    <button
                      type="button"
                      className="ff-agents__revoke-btn"
                      onClick={() => openRevokeConfirm(agent)}
                      aria-label={`Revoke token for agent ${agent.agent_label}`}
                      disabled={revoking && revokeTarget?.id === agent.id}
                    >
                      Revoke Token
                    </button>
                    <button
                      type="button"
                      className="ff-agents__edit-btn"
                      onClick={() => openEditForm(agent)}
                      aria-label={`Edit agent ${agent.agent_label}`}
                    >
                      Edit
                    </button>
                    <button
                      type="button"
                      className="ff-agents__delete-btn"
                      onClick={() => openDeleteConfirm(agent)}
                      aria-label={`Delete agent ${agent.agent_label}`}
                      disabled={deleting && deleteTarget?.id === agent.id}
                    >
                      Delete
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Create agent form / token success drawer */}
      <Drawer
        open={createOpen}
        onClose={handleCloseDrawer}
        title={createdAgent ? 'Agent Created' : 'New Agent'}
        width="500px"
      >
        {createdAgent ? (
          <div className="ff-agents__token-view">
            <p className="ff-agents__token-warning" role="alert">
              <strong>⚠ Copy your API token now.</strong> It will not be shown
              again.
            </p>

            <label className="ff-agents__label" htmlFor="agent-token">
              API Token
            </label>
            <div className="ff-agents__token-box">
              <input
                ref={tokenInputRef}
                id="agent-token"
                type="text"
                className="ff-agents__token-input"
                value={createdAgent.api_token}
                readOnly
                onFocus={(e) => e.target.select()}
              />
              <button
                type="button"
                className="ff-agents__copy-btn"
                onClick={handleCopyToken}
              >
                {copied ? '✓ Copied' : 'Copy'}
              </button>
            </div>

            {copyFailed && (
              <p
                className="ff-agents__token-fallback"
                role="alert"
                aria-live="assertive"
              >
                Automatic copy failed. The token is selected — press
                Cmd/Ctrl+C to copy it manually.
              </p>
            )}

            <div className="ff-agents__token-summary">
              <p>
                <strong>Agent:</strong> {createdAgent.agent_label}
              </p>
            </div>

            <div className="ff-agents__form-actions">
              <button
                type="button"
                className="ff-agents__done-btn"
                onClick={handleCloseDrawer}
              >
                Done
              </button>
            </div>
          </div>
        ) : (
          <form
            className="ff-agents__form"
            onSubmit={handleCreateSubmit}
            noValidate
          >
            <p className="ff-agents__form-desc">
              Register a new agent. The agent will receive an API token that
              is shown <strong>only once</strong> — copy it immediately after
              creation.
            </p>

            <label className="ff-agents__label" htmlFor="agent-label">
              Agent Label <span className="ff-agents__required">*</span>
            </label>
            <input
              id="agent-label"
              type="text"
              className="ff-agents__input"
              value={agentLabel}
              onChange={(e) => setAgentLabel(e.target.value)}
              placeholder="e.g. frontend-bot"
              disabled={creating}
              required
              aria-describedby={createError ? 'agent-form-error' : undefined}
              aria-invalid={createError ? true : undefined}
              autoFocus
            />

            <label className="ff-agents__label">
              Target Roles <span className="ff-agents__required">*</span>
            </label>
            {roles.length === 0 ? (
              <p className="ff-agents__hint">
                No roles available. Create a role first.
              </p>
            ) : (
              <div className="ff-agents__role-list">
                {roles.map((role) => (
                  <label
                    key={role.id}
                    className="ff-agents__role-option"
                  >
                    <input
                      type="checkbox"
                      className="ff-agents__checkbox"
                      checked={selectedRoleIds.includes(role.id)}
                      onChange={() => toggleRole(role.id)}
                      disabled={creating}
                    />
                    <span className="ff-agents__role-label-text">
                      {role.role_label}
                    </span>
                    <span className="ff-agents__role-key-text">
                      {role.role_key}
                    </span>
                  </label>
                ))}
              </div>
            )}

            {createError && (
              <p
                id="agent-form-error"
                className="ff-agents__form-error"
                role="alert"
                aria-live="assertive"
              >
                {createError}
              </p>
            )}

            <div className="ff-agents__form-actions">
              <button
                type="button"
                className="ff-agents__cancel-btn"
                onClick={handleCloseDrawer}
                disabled={creating}
              >
                Cancel
              </button>
              <button
                type="submit"
                className="ff-agents__submit-btn"
                disabled={creating || roles.length === 0}
              >
                {creating ? 'Creating…' : 'Create Agent'}
              </button>
            </div>
          </form>
        )}
      </Drawer>

      {/* Edit agent form drawer */}
      <Drawer
        open={editOpen}
        onClose={() => setEditOpen(false)}
        title="Edit Agent"
        width="500px"
      >
        <form
          className="ff-agents__form"
          onSubmit={handleEditSubmit}
          noValidate
        >
          <p className="ff-agents__form-desc">
            Update this agent's <strong>label</strong> and{' '}
            <strong>target roles</strong>. The agent's API token is not
            affected by these changes.
          </p>

          <label className="ff-agents__label" htmlFor="edit-agent-label">
            Agent Label <span className="ff-agents__required">*</span>
          </label>
          <input
            id="edit-agent-label"
            type="text"
            className="ff-agents__input"
            value={editLabel}
            onChange={(e) => setEditLabel(e.target.value)}
            placeholder="e.g. frontend-bot"
            disabled={updating}
            required
            aria-describedby={editError ? 'edit-agent-form-error' : undefined}
            aria-invalid={editError ? true : undefined}
            autoFocus
          />

          <label className="ff-agents__label">
            Target Roles <span className="ff-agents__required">*</span>
          </label>
          {roles.length === 0 ? (
            <p className="ff-agents__hint">
              No roles available. Create a role first.
            </p>
          ) : (
            <div className="ff-agents__role-list">
              {roles.map((role) => (
                <label
                  key={role.id}
                  className="ff-agents__role-option"
                >
                  <input
                    type="checkbox"
                    className="ff-agents__checkbox"
                    checked={editSelectedRoleIds.includes(role.id)}
                    onChange={() => toggleEditRole(role.id)}
                    disabled={updating}
                  />
                  <span className="ff-agents__role-label-text">
                    {role.role_label}
                  </span>
                  <span className="ff-agents__role-key-text">
                    {role.role_key}
                  </span>
                </label>
              ))}
            </div>
          )}

          {editError && (
            <p
              id="edit-agent-form-error"
              className="ff-agents__form-error"
              role="alert"
              aria-live="assertive"
            >
              {editError}
            </p>
          )}

          <div className="ff-agents__form-actions">
            <button
              type="button"
              className="ff-agents__cancel-btn"
              onClick={() => setEditOpen(false)}
              disabled={updating}
            >
              Cancel
            </button>
            <button
              type="submit"
              className="ff-agents__submit-btn"
              disabled={updating || roles.length === 0}
            >
              {updating ? 'Saving…' : 'Save Changes'}
            </button>
          </div>
        </form>
      </Drawer>

      {/*
        Delete agent confirmation drawer. Reuses the same Drawer component
        as the create/edit forms for visual and behavioral consistency.
        Shows a warning with the agent label and a danger-styled confirm
        button so the user must explicitly confirm the destructive action.
      */}
      <Drawer
        open={deleteOpen}
        onClose={() => setDeleteOpen(false)}
        title="Delete Agent"
        width="500px"
      >
        <div className="ff-agents__confirm">
          <p className="ff-agents__confirm-text">
            Are you sure you want to delete the agent{' '}
            <strong className="ff-agents__confirm-agent">
              {deleteTarget?.agent_label}
            </strong>
            ?
          </p>
          <p className="ff-agents__confirm-warning">
            This action cannot be undone. The agent's API token will be
            revoked and it will no longer be able to claim or work on jobs.
          </p>

          {deleteError && (
            <p
              className="ff-agents__form-error"
              role="alert"
              aria-live="assertive"
            >
              {deleteError}
            </p>
          )}

          <div className="ff-agents__form-actions">
            <button
              type="button"
              className="ff-agents__cancel-btn"
              onClick={() => setDeleteOpen(false)}
              disabled={deleting}
            >
              Cancel
            </button>
            <button
              type="button"
              className="ff-agents__delete-confirm-btn"
              onClick={handleDeleteConfirm}
              disabled={deleting}
            >
              {deleting ? 'Deleting…' : 'Confirm Delete'}
            </button>
          </div>
        </div>
      </Drawer>

      {/*
        Revoke token confirmation drawer. Reuses the same Drawer component
        as the create/edit/delete flows. Shows a warning with the agent label
        and a danger-styled confirm button so the user must explicitly
        confirm the destructive action.
      */}
      <Drawer
        open={revokeOpen}
        onClose={() => setRevokeOpen(false)}
        title="Revoke Token"
        width="500px"
      >
        <div className="ff-agents__confirm">
          <p className="ff-agents__confirm-text">
            Are you sure you want to revoke the API token for the agent{' '}
            <strong className="ff-agents__confirm-agent">
              {revokeTarget?.agent_label}
            </strong>
            ?
          </p>
          <p className="ff-agents__confirm-warning">
            This will invalidate all active tokens for this agent. The agent
            will no longer be able to authenticate until a new token is
            generated.
          </p>

          {revokeError && (
            <p
              className="ff-agents__form-error"
              role="alert"
              aria-live="assertive"
            >
              {revokeError}
            </p>
          )}

          <div className="ff-agents__form-actions">
            <button
              type="button"
              className="ff-agents__cancel-btn"
              onClick={() => setRevokeOpen(false)}
              disabled={revoking}
            >
              Cancel
            </button>
            <button
              type="button"
              className="ff-agents__delete-confirm-btn"
              onClick={handleRevokeConfirm}
              disabled={revoking}
            >
              {revoking ? 'Revoking…' : 'Confirm Revoke'}
            </button>
          </div>
        </div>
      </Drawer>

      {/*
        New agent token drawer. Reuses the same Drawer component as the
        create/edit/delete flows. Shows a confirmation with the agent label
        and a "Generate Token" button; on success, switches to the one-time
        token view with a copy mechanism (reusing the token-view styles).
      */}
      <Drawer
        open={tokenOpen}
        onClose={handleCloseTokenDrawer}
        title={createdToken ? 'Token Created' : 'New Agent Token'}
        width="500px"
      >
        {createdToken ? (
          <div className="ff-agents__token-view">
            <p className="ff-agents__token-warning" role="alert">
              <strong>⚠ Copy your API token now.</strong> It will not be shown
              again.
            </p>

            <label className="ff-agents__label" htmlFor="new-agent-token">
              API Token
            </label>
            <div className="ff-agents__token-box">
              <input
                ref={newTokenInputRef}
                id="new-agent-token"
                type="text"
                className="ff-agents__token-input"
                value={createdToken.api_token}
                readOnly
                onFocus={(e) => e.target.select()}
              />
              <button
                type="button"
                className="ff-agents__copy-btn"
                onClick={handleNewTokenCopy}
              >
                {tokenCopied ? '✓ Copied' : 'Copy'}
              </button>
            </div>

            {tokenCopyFailed && (
              <p
                className="ff-agents__token-fallback"
                role="alert"
                aria-live="assertive"
              >
                Automatic copy failed. The token is selected — press
                Cmd/Ctrl+C to copy it manually.
              </p>
            )}

            <div className="ff-agents__token-summary">
              <p>
                <strong>Agent:</strong> {tokenAgent?.agent_label}
              </p>
            </div>

            <div className="ff-agents__form-actions">
              <button
                type="button"
                className="ff-agents__done-btn"
                onClick={handleCloseTokenDrawer}
              >
                Done
              </button>
            </div>
          </div>
        ) : (
          <div className="ff-agents__confirm">
            <p className="ff-agents__confirm-text">
              Generate a new API token for the agent{' '}
              <strong className="ff-agents__confirm-agent">
                {tokenAgent?.agent_label}
              </strong>
              ?
            </p>
            <p className="ff-agents__confirm-warning">
              The new token will be shown <strong>only once</strong> — copy it
              immediately after creation. Existing tokens for this agent remain
              valid.
            </p>

            {tokenError && (
              <p
                className="ff-agents__form-error"
                role="alert"
                aria-live="assertive"
              >
                {tokenError}
              </p>
            )}

            <div className="ff-agents__form-actions">
              <button
                type="button"
                className="ff-agents__cancel-btn"
                onClick={handleCloseTokenDrawer}
                disabled={tokenGenerating}
              >
                Cancel
              </button>
              <button
                type="button"
                className="ff-agents__submit-btn"
                onClick={handleGenerateToken}
                disabled={tokenGenerating}
              >
                {tokenGenerating ? 'Generating…' : 'Generate Token'}
              </button>
            </div>
          </div>
        )}
      </Drawer>
    </div>
  )
}

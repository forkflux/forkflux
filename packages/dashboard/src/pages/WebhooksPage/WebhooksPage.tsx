import { useEffect, useRef, useState } from 'react'
import { Drawer } from '../../components/Drawer/Drawer'
import { formatDate } from '../../lib/jobs/jobs'
import { jobService } from '@job-service'
import { useInboundWebhookTokens } from '../../store/hooks'
import type {
  CreateInboundWebhookTokenResponse,
  InboundWebhookToken,
} from '../../types/job'
import './WebhooksPage.scss'

type WebhookTab = 'inbound' | 'outbound'

export function WebhooksPage() {
  const {
    items: tokens,
    isLoading,
    error,
    fetchedAt,
    fetch: fetchTokens,
  } = useInboundWebhookTokens()

  // Active tab — Inbound is wired to the API; Outbound is a placeholder.
  const [tab, setTab] = useState<WebhookTab>('inbound')

  // Create-token drawer state (purely page-local UI state — stays here).
  const [createOpen, setCreateOpen] = useState(false)
  const [creating, setCreating] = useState(false)
  const [createError, setCreateError] = useState<string | null>(null)
  const [createdToken, setCreatedToken] =
    useState<CreateInboundWebhookTokenResponse | null>(null)
  const [copied, setCopied] = useState(false)
  const [copyFailed, setCopyFailed] = useState(false)
  const tokenInputRef = useRef<HTMLInputElement>(null)

  // Revoke-token confirmation state (purely page-local UI state — stays here).
  const [revokeOpen, setRevokeOpen] = useState(false)
  const [revokeTarget, setRevokeTarget] = useState<InboundWebhookToken | null>(
    null,
  )
  const [revoking, setRevoking] = useState(false)
  const [revokeError, setRevokeError] = useState<string | null>(null)

  // Load inbound webhook tokens on mount via the shared store slice.
  useEffect(() => {
    void fetchTokens()
  }, [fetchTokens])

  /** Open the create-token drawer and reset state. */
  function openCreateForm() {
    setCreateError(null)
    setCreatedToken(null)
    setCopied(false)
    setCopyFailed(false)
    setCreateOpen(true)
  }

  /**
   * Copy the API token to the clipboard. Falls back to selecting the token
   * input if the clipboard API is unavailable.
   */
  async function handleCopyToken() {
    if (!createdToken) return
    try {
      await navigator.clipboard.writeText(createdToken.api_token)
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
   * Create a new inbound webhook token. On success, switches the drawer to
   * the one-time token view. On error, displays a user-friendly message.
   */
  async function handleCreate() {
    setCreating(true)
    setCreateError(null)

    try {
      const result = await jobService.createInboundWebhookToken()
      setCreatedToken(result)
      setCopied(false)
    } catch (err) {
      setCreateError(
        err instanceof Error
          ? err.message
          : 'Failed to create webhook token. Please try again.',
      )
    } finally {
      setCreating(false)
    }
  }

  /**
   * Close the create drawer. If a token was just shown, force-refetch the
   * tokens slice so the new token appears in the table. Reset all state.
   */
  function handleCloseCreateDrawer() {
    setCreateOpen(false)
    if (createdToken) {
      // Force a refetch bypassing the cache so the just-created token shows up.
      void fetchTokens(true)
    }
    setCreatedToken(null)
    setCreateError(null)
    setCopied(false)
    setCopyFailed(false)
  }

  /** Open the revoke confirmation drawer for a token. */
  function openRevokeConfirm(token: InboundWebhookToken) {
    setRevokeTarget(token)
    setRevokeError(null)
    setRevokeOpen(true)
  }

  /**
   * Revoke the selected inbound webhook token. On success, force-refetch the
   * tokens slice so the revoked token disappears from the table.
   */
  async function handleRevokeConfirm() {
    if (!revokeTarget) return

    setRevoking(true)
    setRevokeError(null)

    try {
      await jobService.revokeInboundWebhookToken(revokeTarget.id)
      setRevokeOpen(false)
      setRevokeTarget(null)
      // Force a refetch bypassing the cache so the revoked token disappears.
      void fetchTokens(true)
    } catch (err) {
      setRevokeError(
        err instanceof Error
          ? err.message
          : 'Failed to revoke webhook token. Please try again.',
      )
    } finally {
      setRevoking(false)
    }
  }

  // Show the full-page loading state only on the initial load (no completed
  // fetch yet). Background refetches (fetchTokens(true)) keep the existing
  // page content visible instead of flashing the loading message.
  if (isLoading && fetchedAt === null) {
    return <div className="ff-webhooks">Loading webhooks…</div>
  }

  if (error) {
    return (
      <div className="ff-webhooks ff-webhooks--error">
        Error: {error}
      </div>
    )
  }

  return (
    <div className="ff-webhooks">
      <div className="ff-webhooks__header">
        <h1>Webhooks</h1>
      </div>

      <div className="ff-webhooks__tabs" role="tablist" aria-label="Webhook types">
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'inbound'}
          className={`ff-webhooks__tab${tab === 'inbound' ? ' ff-webhooks__tab--active' : ''}`}
          onClick={() => setTab('inbound')}
        >
          Inbound
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'outbound'}
          className={`ff-webhooks__tab${tab === 'outbound' ? ' ff-webhooks__tab--active' : ''}`}
          onClick={() => setTab('outbound')}
        >
          Outbound
        </button>
      </div>

      {tab === 'inbound' ? (
        <section
          role="tabpanel"
          aria-label="Inbound webhooks"
          className="ff-webhooks__panel"
        >
          <div className="ff-webhooks__panel-header">
            <p className="ff-webhooks__panel-desc">
              Inbound webhooks let external systems push jobs into ForkFlux by
              POSTing to the webhook URL with a token. Create a token to get a
              one-time secret.{' '}
              <a
                className="ff-webhooks__docs-link"
                href="https://docs.forkflux.ai/api-reference/create-job-api-v-1-webhooks-jobs-post"
                target="_blank"
                rel="noopener noreferrer"
              >
                You can find available inbound webhooks here.
              </a>
            </p>
            <button
              type="button"
              className="ff-webhooks__add-btn"
              onClick={openCreateForm}
            >
              + Create Token
            </button>
          </div>

          {tokens.length === 0 ? (
            <p className="ff-webhooks__empty">
              No inbound webhook tokens yet. Create one to start receiving
              webhooks.
            </p>
          ) : (
            <div className="ff-webhooks__table-wrap">
              <table className="ff-webhooks__table">
                <thead>
                  <tr>
                    <th className="ff-webhooks__th">ID</th>
                    <th className="ff-webhooks__th">Created</th>
                    <th className="ff-webhooks__th">Last Used</th>
                    <th className="ff-webhooks__th ff-webhooks__th--actions">
                      Actions
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {tokens.map((token) => (
                    <tr key={token.id} className="ff-webhooks__row">
                      <td className="ff-webhooks__td ff-webhooks__td--mono">
                        #{token.id}
                      </td>
                      <td className="ff-webhooks__td ff-webhooks__td--muted">
                        {formatDate(token.created_at)}
                      </td>
                      <td className="ff-webhooks__td ff-webhooks__td--muted">
                        {token.last_used_at
                          ? formatDate(token.last_used_at)
                          : '—'}
                      </td>
                      <td className="ff-webhooks__td ff-webhooks__td--actions">
                        <button
                          type="button"
                          className="ff-webhooks__revoke-btn"
                          onClick={() => openRevokeConfirm(token)}
                          aria-label={`Revoke webhook token #${token.id}`}
                          disabled={revoking && revokeTarget?.id === token.id}
                        >
                          Revoke
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      ) : (
        <section
          role="tabpanel"
          aria-label="Outbound webhooks"
          className="ff-webhooks__panel"
        >
          <div className="ff-webhooks__placeholder">
            <h2 className="ff-webhooks__placeholder-title">
              Outbound webhooks — coming soon
            </h2>
            <p className="ff-webhooks__placeholder-text">
              Outbound webhooks will let ForkFlux notify external systems when
              jobs change state. This section is not implemented yet.
            </p>
          </div>
        </section>
      )}

      {/* Create-token drawer / one-time token view */}
      <Drawer
        open={createOpen}
        onClose={handleCloseCreateDrawer}
        title={createdToken ? 'Token Created' : 'New Inbound Webhook Token'}
        width="500px"
      >
        {createdToken ? (
          <div className="ff-webhooks__token-view">
            <p className="ff-webhooks__token-warning" role="alert">
              <strong>⚠ Copy your webhook token now.</strong> It will not be
              shown again.
            </p>

            <label className="ff-webhooks__label" htmlFor="webhook-token">
              Webhook Token
            </label>
            <div className="ff-webhooks__token-box">
              <input
                ref={tokenInputRef}
                id="webhook-token"
                type="text"
                className="ff-webhooks__token-input"
                value={createdToken.api_token}
                readOnly
                onFocus={(e) => e.target.select()}
              />
              <button
                type="button"
                className="ff-webhooks__copy-btn"
                onClick={handleCopyToken}
              >
                {copied ? '✓ Copied' : 'Copy'}
              </button>
            </div>

            {copyFailed && (
              <p
                className="ff-webhooks__token-fallback"
                role="alert"
                aria-live="assertive"
              >
                Automatic copy failed. The token is selected — press Cmd/Ctrl+C
                to copy it manually.
              </p>
            )}

            <div className="ff-webhooks__form-actions">
              <button
                type="button"
                className="ff-webhooks__done-btn"
                onClick={handleCloseCreateDrawer}
              >
                Done
              </button>
            </div>
          </div>
        ) : (
          <div className="ff-webhooks__confirm">
            <p className="ff-webhooks__confirm-text">
              Create a new inbound webhook token?
            </p>
            <p className="ff-webhooks__confirm-warning">
              The token will be shown <strong>only once</strong> — copy it
              immediately after creation. Use it to authenticate webhook
              requests to ForkFlux.
            </p>

            {createError && (
              <p
                className="ff-webhooks__form-error"
                role="alert"
                aria-live="assertive"
              >
                {createError}
              </p>
            )}

            <div className="ff-webhooks__form-actions">
              <button
                type="button"
                className="ff-webhooks__cancel-btn"
                onClick={handleCloseCreateDrawer}
                disabled={creating}
              >
                Cancel
              </button>
              <button
                type="button"
                className="ff-webhooks__submit-btn"
                onClick={handleCreate}
                disabled={creating}
              >
                {creating ? 'Creating…' : 'Create Token'}
              </button>
            </div>
          </div>
        )}
      </Drawer>

      {/* Revoke-token confirmation drawer */}
      <Drawer
        open={revokeOpen}
        onClose={() => setRevokeOpen(false)}
        title="Revoke Webhook Token"
        width="500px"
      >
        <div className="ff-webhooks__confirm">
          <p className="ff-webhooks__confirm-text">
            Are you sure you want to revoke the inbound webhook token{' '}
            <strong className="ff-webhooks__confirm-token">
              #{revokeTarget?.id}
            </strong>
            ?
          </p>
          <p className="ff-webhooks__confirm-warning">
            This action cannot be undone. Webhook requests using this token
            will no longer be accepted.
          </p>

          {revokeError && (
            <p
              className="ff-webhooks__form-error"
              role="alert"
              aria-live="assertive"
            >
              {revokeError}
            </p>
          )}

          <div className="ff-webhooks__form-actions">
            <button
              type="button"
              className="ff-webhooks__cancel-btn"
              onClick={() => setRevokeOpen(false)}
              disabled={revoking}
            >
              Cancel
            </button>
            <button
              type="button"
              className="ff-webhooks__delete-confirm-btn"
              onClick={handleRevokeConfirm}
              disabled={revoking}
            >
              {revoking ? 'Revoking…' : 'Confirm Revoke'}
            </button>
          </div>
        </div>
      </Drawer>
    </div>
  )
}

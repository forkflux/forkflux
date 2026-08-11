/**
 * Inbound-webhook-tokens slice of the global Zustand store.
 *
 * `WebhooksPage` is the sole consumer. It exposes the standard
 * `fetch/force/invalidate` cache contract so the Inbound tab can list active
 * tokens. Mutations (create/revoke) are performed by the page directly via
 * `jobService`, then the page calls `invalidate()` + `fetch(true)` to refresh
 * the list — matching the RolesPage/AgentsPage mutation pattern.
 *
 * The in-flight promise lives in slice state (`_inFlight`) rather than a
 * module-level variable so a test-driven `resetStore()` cleanly wipes it —
 * otherwise a "loading" test that never resolves its fetch would pin an
 * in-flight promise for every subsequent test, freezing them on "Loading…".
 * The leading underscore marks it as internal (no selector reads it).
 *
 * Nested under the `webhooks` key on the store root.
 */

import type { StateCreator } from 'zustand'
import { jobService } from '@job-service'
import type { InboundWebhookToken } from '../types/job.ts'

const CACHE_TTL_MS = 60_000

export interface WebhooksState {
  inboundTokens: InboundWebhookToken[]
  isLoading: boolean
  error: string | null
  fetchedAt: number | null
  /** Internal: the current in-flight fetch promise (for request coalescing). */
  _inFlight: Promise<void> | null
}

export interface WebhooksActions {
  fetch: (force?: boolean) => Promise<void>
  invalidate: () => void
}

export type WebhooksSlice = { webhooks: WebhooksState & WebhooksActions }

export const createWebhooksSlice: StateCreator<
  WebhooksSlice,
  [],
  [],
  WebhooksSlice
> = (set, get) => ({
  webhooks: {
    inboundTokens: [],
    isLoading: false,
    error: null,
    fetchedAt: null,
    _inFlight: null,

    async fetch(force = false) {
      const { fetchedAt, _inFlight } = get().webhooks
      const fresh = fetchedAt !== null && Date.now() - fetchedAt < CACHE_TTL_MS
      if (!force && fresh) return
      // Coalesce concurrent non-forced fetches onto the in-flight request, but
      // let force=true start a fresh request even if one is already running.
      if (!force && _inFlight) return _inFlight

      set((s) => ({ webhooks: { ...s.webhooks, isLoading: true, error: null } }))
      const inFlight = jobService
        .fetchInboundWebhookTokens()
        .then((data) => {
          set((s) => ({
            webhooks: {
              ...s.webhooks,
              inboundTokens: data,
              fetchedAt: Date.now(),
              isLoading: false,
              _inFlight: null,
            },
          }))
        })
        .catch((err) => {
          set((s) => ({
            webhooks: {
              ...s.webhooks,
              isLoading: false,
              error:
                err instanceof Error
                  ? err.message
                  : 'Failed to load webhook tokens',
              _inFlight: null,
            },
          }))
        })
      set((s) => ({ webhooks: { ...s.webhooks, _inFlight: inFlight } }))
      return inFlight
    },

    invalidate() {
      set((s) => ({ webhooks: { ...s.webhooks, fetchedAt: null } }))
    },
  },
})

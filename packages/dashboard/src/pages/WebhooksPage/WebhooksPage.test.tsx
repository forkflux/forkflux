import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest'
import { screen, waitFor, fireEvent } from '@testing-library/react'
import { WebhooksPage } from './WebhooksPage'
import {
  renderWithRouter,
  createMockInboundWebhookToken,
  createMockCreateInboundWebhookTokenResponse,
} from '../../test/utils'
import { resetStore } from '../../store/index'
import '@testing-library/jest-dom/vitest'

// Use vi.hoisted so the mock service is created before the hoisted vi.mock
// factory runs.
const { mockService } = vi.hoisted(() => {
  const service = {
    fetchInboundWebhookTokens: vi.fn(),
    createInboundWebhookToken: vi.fn(),
    revokeInboundWebhookToken: vi.fn(),
  }
  return { mockService: service }
})

vi.mock('@job-service', () => ({
  jobService: mockService,
}))

const fetchTokensMock = vi.mocked(mockService.fetchInboundWebhookTokens)
const createTokenMock = vi.mocked(mockService.createInboundWebhookToken)
const revokeTokenMock = vi.mocked(mockService.revokeInboundWebhookToken)

describe('WebhooksPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    // Reset the shared Zustand store so a fresh `fetchedAt` from a previous
    // test can't short-circuit this test's `fetch()` via the cache-skip path.
    resetStore()
    fetchTokensMock.mockResolvedValue([])
    createTokenMock.mockResolvedValue(createMockCreateInboundWebhookTokenResponse())
    revokeTokenMock.mockResolvedValue(undefined)
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  describe('loading state', () => {
    it('shows loading message while fetching', () => {
      fetchTokensMock.mockReturnValue(new Promise(() => {}))
      renderWithRouter(<WebhooksPage />)
      expect(screen.getByText('Loading webhooks…')).toBeInTheDocument()
    })
  })

  describe('error state', () => {
    it('shows error message when fetch rejects', async () => {
      fetchTokensMock.mockRejectedValue(new Error('Network error'))
      renderWithRouter(<WebhooksPage />)
      await waitFor(() => {
        expect(screen.getByText(/Error: Network error/)).toBeInTheDocument()
      })
    })

    it('shows generic error for non-Error rejections', async () => {
      fetchTokensMock.mockRejectedValue('string error')
      renderWithRouter(<WebhooksPage />)
      await waitFor(() => {
        expect(
          screen.getByText(/Error: Failed to load webhook tokens/),
        ).toBeInTheDocument()
      })
    })
  })

  describe('empty state', () => {
    it('shows empty message when no inbound tokens exist', async () => {
      fetchTokensMock.mockResolvedValue([])
      renderWithRouter(<WebhooksPage />)
      await waitFor(() => {
        expect(
          screen.getByText(/No inbound webhook tokens yet/),
        ).toBeInTheDocument()
      })
    })
  })

  describe('docs link', () => {
    it('renders the inbound webhooks docs link with the correct href', async () => {
      fetchTokensMock.mockResolvedValue([])
      renderWithRouter(<WebhooksPage />)
      await waitFor(() => {
        expect(
          screen.getByText(/No inbound webhook tokens yet/),
        ).toBeInTheDocument()
      })

      const link = screen.getByRole('link', {
        name: 'You can find available inbound webhooks here.',
      })
      expect(link).toHaveAttribute(
        'href',
        'https://docs.forkflux.ai/api-reference/create-job-api-v-1-webhooks-jobs-post',
      )
      expect(link).toHaveAttribute('target', '_blank')
    })
  })

  describe('data rendering', () => {
    it('renders inbound token rows with id, created, and last used', async () => {
      fetchTokensMock.mockResolvedValue([
        createMockInboundWebhookToken({
          id: 1,
          created_at: '2026-08-11T10:00:00Z',
          last_used_at: '2026-08-11T12:00:00Z',
        }),
        createMockInboundWebhookToken({
          id: 2,
          created_at: '2026-08-11T11:00:00Z',
          last_used_at: null,
        }),
      ])
      renderWithRouter(<WebhooksPage />)
      await waitFor(() => {
        expect(screen.getByText('#1')).toBeInTheDocument()
        expect(screen.getByText('#2')).toBeInTheDocument()
      })
      // A token with no last_used_at shows an em dash.
      expect(screen.getAllByText('—').length).toBeGreaterThan(0)
    })
  })

  describe('outbound tab', () => {
    it('shows the outbound placeholder when the Outbound tab is selected', async () => {
      fetchTokensMock.mockResolvedValue([])
      renderWithRouter(<WebhooksPage />)
      await waitFor(() => {
        expect(screen.getByText(/No inbound webhook tokens yet/)).toBeInTheDocument()
      })

      fireEvent.click(screen.getByRole('tab', { name: 'Outbound' }))
      expect(
        screen.getByText(/Outbound webhooks — coming soon/),
      ).toBeInTheDocument()
    })
  })

  describe('create token flow', () => {
    it('creates a token and shows the one-time token view', async () => {
      fetchTokensMock.mockResolvedValue([])
      createTokenMock.mockResolvedValue(
        createMockCreateInboundWebhookTokenResponse({
          token_id: 7,
          api_token: 'ff_mock_secret_token',
        }),
      )
      renderWithRouter(<WebhooksPage />)
      await waitFor(() => {
        expect(screen.getByText(/No inbound webhook tokens yet/)).toBeInTheDocument()
      })

      fireEvent.click(screen.getByRole('button', { name: '+ Create Token' }))
      fireEvent.click(screen.getByRole('button', { name: 'Create Token' }))

      await waitFor(() => {
        expect(createTokenMock).toHaveBeenCalledTimes(1)
        expect(screen.getByText(/Copy your webhook token now/)).toBeInTheDocument()
        expect(screen.getByDisplayValue('ff_mock_secret_token')).toBeInTheDocument()
      })
    })

    it('shows an error message when creation fails', async () => {
      fetchTokensMock.mockResolvedValue([])
      createTokenMock.mockRejectedValue(new Error('Creation failed'))
      renderWithRouter(<WebhooksPage />)
      await waitFor(() => {
        expect(screen.getByText(/No inbound webhook tokens yet/)).toBeInTheDocument()
      })

      fireEvent.click(screen.getByRole('button', { name: '+ Create Token' }))
      fireEvent.click(screen.getByRole('button', { name: 'Create Token' }))

      await waitFor(() => {
        expect(screen.getByText('Creation failed')).toBeInTheDocument()
      })
    })
  })

  describe('revoke token flow', () => {
    it('revokes a token after confirmation', async () => {
      fetchTokensMock.mockResolvedValue([
        createMockInboundWebhookToken({ id: 1 }),
      ])
      renderWithRouter(<WebhooksPage />)
      await waitFor(() => {
        expect(screen.getByText('#1')).toBeInTheDocument()
      })

      fireEvent.click(
        screen.getByRole('button', { name: 'Revoke webhook token #1' }),
      )
      fireEvent.click(screen.getByRole('button', { name: 'Confirm Revoke' }))

      await waitFor(() => {
        expect(revokeTokenMock).toHaveBeenCalledWith(1)
      })
    })

    it('shows an error message when revocation fails', async () => {
      fetchTokensMock.mockResolvedValue([
        createMockInboundWebhookToken({ id: 1 }),
      ])
      revokeTokenMock.mockRejectedValue(new Error('Revoke failed'))
      renderWithRouter(<WebhooksPage />)
      await waitFor(() => {
        expect(screen.getByText('#1')).toBeInTheDocument()
      })

      fireEvent.click(
        screen.getByRole('button', { name: 'Revoke webhook token #1' }),
      )
      fireEvent.click(screen.getByRole('button', { name: 'Confirm Revoke' }))

      await waitFor(() => {
        expect(screen.getByText('Revoke failed')).toBeInTheDocument()
      })
    })
  })
})

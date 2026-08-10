import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest'
import { screen, waitFor, fireEvent } from '@testing-library/react'
import { AgentsPage } from './AgentsPage'
import {
  renderWithRouter,
  createMockAgent,
  createMockRole,
  createMockCreateAgentResponse,
  createMockCreateAgentTokenResponse,
  createMockUpdateAgentResponse,
} from '../../test/utils'
import { resetStore } from '../../store/index'
import '@testing-library/jest-dom/vitest'

// Use vi.hoisted so the mock service is created before the hoisted vi.mock
// factory runs.
const { mockService } = vi.hoisted(() => {
  const service = {
    fetchAgents: vi.fn(),
    fetchRoles: vi.fn(),
    createAgent: vi.fn(),
    updateAgent: vi.fn(),
    deleteAgent: vi.fn(),
    createAgentToken: vi.fn(),
    removeAgentToken: vi.fn(),
  }
  return { mockService: service }
})

vi.mock('@job-service', () => ({
  jobService: mockService,
}))

const fetchAgentsMock = vi.mocked(mockService.fetchAgents)
const fetchRolesMock = vi.mocked(mockService.fetchRoles)
const createAgentMock = vi.mocked(mockService.createAgent)
const updateAgentMock = vi.mocked(mockService.updateAgent)
const deleteAgentMock = vi.mocked(mockService.deleteAgent)
const createAgentTokenMock = vi.mocked(mockService.createAgentToken)
const removeAgentTokenMock = vi.mocked(mockService.removeAgentToken)

const MOCK_ROLES = [
  createMockRole({ id: 1, role_key: 'frontend', role_label: 'Frontend Engineer' }),
  createMockRole({ id: 2, role_key: 'backend', role_label: 'Backend Engineer' }),
]

describe('AgentsPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    // Reset the shared Zustand store so a fresh `fetchedAt` from a previous
    // test can't short-circuit this test's `fetch()` via the cache-skip path.
    resetStore()
    fetchAgentsMock.mockResolvedValue([])
    fetchRolesMock.mockResolvedValue(MOCK_ROLES)
    createAgentMock.mockResolvedValue(createMockCreateAgentResponse())
    updateAgentMock.mockResolvedValue(createMockUpdateAgentResponse())
    deleteAgentMock.mockResolvedValue(undefined)
    createAgentTokenMock.mockResolvedValue(
      createMockCreateAgentTokenResponse(),
    )
    removeAgentTokenMock.mockResolvedValue(undefined)
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  describe('loading state', () => {
    it('shows loading message while fetching', () => {
      fetchAgentsMock.mockReturnValue(new Promise(() => {}))
      renderWithRouter(<AgentsPage />)
      expect(screen.getByText('Loading agents…')).toBeInTheDocument()
    })
  })

  describe('error state', () => {
    it('shows error message when fetchAgents rejects', async () => {
      fetchAgentsMock.mockRejectedValue(new Error('Network error'))
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText(/Error: Network error/)).toBeInTheDocument()
      })
    })

    it('shows generic error for non-Error rejections', async () => {
      fetchAgentsMock.mockRejectedValue('string error')
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(
          screen.getByText(/Error: Failed to load agents/),
        ).toBeInTheDocument()
      })
    })

    it('surfaces error message when fetchRoles rejects', async () => {
      fetchRolesMock.mockRejectedValue(new Error('Roles unavailable'))
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(
          screen.getByText(/Error: Roles unavailable/),
        ).toBeInTheDocument()
      })
    })

    it('surfaces generic error for non-Error roles rejections', async () => {
      fetchRolesMock.mockRejectedValue('roles boom')
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(
          screen.getByText(/Error: Failed to load roles/),
        ).toBeInTheDocument()
      })
    })
  })

  describe('empty state', () => {
    it('shows empty message when no agents exist', async () => {
      fetchAgentsMock.mockResolvedValue([])
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(
          screen.getByText(/No agents have been registered yet/),
        ).toBeInTheDocument()
      })
    })
  })

  describe('data rendering', () => {
    it('renders agent rows with label, roles, and created date', async () => {
      fetchAgentsMock.mockResolvedValue([
        createMockAgent({
          id: 1,
          agent_label: 'frontend-bot',
          created_at: '2026-07-16T10:00:00Z',
          roles: [{ role_key: 'frontend', role_label: 'Frontend Engineer' }],
        }),
        createMockAgent({
          id: 2,
          agent_label: 'backend-bot',
          created_at: '2026-07-17T12:30:00Z',
          roles: [{ role_key: 'backend', role_label: 'Backend Engineer' }],
        }),
      ])
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('frontend-bot')).toBeInTheDocument()
        expect(screen.getByText('backend-bot')).toBeInTheDocument()
      })
    })

    it('renders role badges for agents with roles', async () => {
      fetchAgentsMock.mockResolvedValue([
        createMockAgent({
          id: 1,
          agent_label: 'fullstack-agent',
          roles: [
            { role_key: 'frontend', role_label: 'Frontend Engineer' },
            { role_key: 'backend', role_label: 'Backend Engineer' },
          ],
        }),
      ])
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        const badges = screen.getAllByText('Frontend Engineer')
        expect(badges).toHaveLength(1)
        expect(screen.getByText('Backend Engineer')).toBeInTheDocument()
      })
    })

    it('shows em-dash for agents with no roles', async () => {
      fetchAgentsMock.mockResolvedValue([
        createMockAgent({
          id: 1,
          agent_label: 'roleless-agent',
          roles: [],
        }),
      ])
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('roleless-agent')).toBeInTheDocument()
        expect(screen.getByText('—')).toBeInTheDocument()
      })
    })

    it('shows the total count', async () => {
      fetchAgentsMock.mockResolvedValue([
        createMockAgent({ id: 1 }),
        createMockAgent({ id: 2 }),
        createMockAgent({ id: 3 }),
      ])
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('3 total')).toBeInTheDocument()
      })
    })
  })

  describe('create agent flow', () => {
    it('shows + New Agent button', async () => {
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('+ New Agent')).toBeInTheDocument()
      })
    })

    it('opens the create form drawer when + New Agent is clicked', async () => {
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('+ New Agent')).toBeInTheDocument()
      })
      fireEvent.click(screen.getByText('+ New Agent'))
      expect(
        screen.getByRole('dialog', { name: 'New Agent' }),
      ).toBeInTheDocument()
      expect(screen.getByLabelText(/Agent Label/i)).toBeInTheDocument()
    })

    it('renders role checkboxes from fetched roles', async () => {
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('+ New Agent')).toBeInTheDocument()
      })
      fireEvent.click(screen.getByText('+ New Agent'))
      expect(screen.getByText('Frontend Engineer')).toBeInTheDocument()
      expect(screen.getByText('Backend Engineer')).toBeInTheDocument()
    })

    it('shows hint when no roles are available', async () => {
      fetchRolesMock.mockResolvedValue([])
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('+ New Agent')).toBeInTheDocument()
      })
      fireEvent.click(screen.getByText('+ New Agent'))
      expect(screen.getByText(/No roles available/i)).toBeInTheDocument()
    })

    it('validates that agent label is required', async () => {
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('+ New Agent')).toBeInTheDocument()
      })
      fireEvent.click(screen.getByText('+ New Agent'))

      // Select a role but leave label empty.
      fireEvent.click(screen.getByText('Frontend Engineer'))
      fireEvent.click(screen.getByText('Create Agent'))

      expect(
        screen.getByText('Please provide an agent label.'),
      ).toBeInTheDocument()
      expect(createAgentMock).not.toHaveBeenCalled()
    })

    it('validates that at least one role is selected', async () => {
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('+ New Agent')).toBeInTheDocument()
      })
      fireEvent.click(screen.getByText('+ New Agent'))

      fireEvent.change(screen.getByLabelText(/Agent Label/i), {
        target: { value: 'my-bot' },
      })
      fireEvent.click(screen.getByText('Create Agent'))

      expect(
        screen.getByText('Please select at least one role.'),
      ).toBeInTheDocument()
      expect(createAgentMock).not.toHaveBeenCalled()
    })

    it('calls createAgent with correct arguments on submit', async () => {
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('+ New Agent')).toBeInTheDocument()
      })
      fireEvent.click(screen.getByText('+ New Agent'))

      fireEvent.change(screen.getByLabelText(/Agent Label/i), {
        target: { value: 'my-new-bot' },
      })
      fireEvent.click(screen.getByText('Frontend Engineer'))
      fireEvent.click(screen.getByText('Create Agent'))

      await waitFor(() => {
        expect(createAgentMock).toHaveBeenCalledWith('my-new-bot', [1])
      })
    })

    it('shows the token success view after successful creation', async () => {
      createAgentMock.mockResolvedValue(
        createMockCreateAgentResponse({
          agent_label: 'my-bot',
          api_token: 'ff_secret_token_xyz',
        }),
      )
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('+ New Agent')).toBeInTheDocument()
      })
      fireEvent.click(screen.getByText('+ New Agent'))

      fireEvent.change(screen.getByLabelText(/Agent Label/i), {
        target: { value: 'my-bot' },
      })
      fireEvent.click(screen.getByText('Frontend Engineer'))
      fireEvent.click(screen.getByText('Create Agent'))

      await waitFor(() => {
        expect(
          screen.getByRole('dialog', { name: 'Agent Created' }),
        ).toBeInTheDocument()
      })
      expect(screen.getByDisplayValue('ff_secret_token_xyz')).toBeInTheDocument()
      expect(
        screen.getByText(/will not be shown again/i),
      ).toBeInTheDocument()
      expect(screen.getByText('Done')).toBeInTheDocument()
    })

    it('copies token to clipboard when Copy is clicked', async () => {
      const writeText = vi.fn().mockResolvedValue(undefined)
      Object.assign(navigator, {
        clipboard: { writeText },
      })

      createAgentMock.mockResolvedValue(
        createMockCreateAgentResponse({
          api_token: 'ff_copy_me',
        }),
      )
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('+ New Agent')).toBeInTheDocument()
      })
      fireEvent.click(screen.getByText('+ New Agent'))

      fireEvent.change(screen.getByLabelText(/Agent Label/i), {
        target: { value: 'my-bot' },
      })
      fireEvent.click(screen.getByText('Frontend Engineer'))
      fireEvent.click(screen.getByText('Create Agent'))

      await waitFor(() => {
        expect(screen.getByDisplayValue('ff_copy_me')).toBeInTheDocument()
      })
      fireEvent.click(screen.getByText('Copy'))

      await waitFor(() => {
        expect(writeText).toHaveBeenCalledWith('ff_copy_me')
        expect(screen.getByText('✓ Copied')).toBeInTheDocument()
      })
    })

    it('shows error message when createAgent rejects', async () => {
      createAgentMock.mockRejectedValue(
        new Error('One or more selected roles no longer exist.'),
      )
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('+ New Agent')).toBeInTheDocument()
      })
      fireEvent.click(screen.getByText('+ New Agent'))

      fireEvent.change(screen.getByLabelText(/Agent Label/i), {
        target: { value: 'my-bot' },
      })
      fireEvent.click(screen.getByText('Frontend Engineer'))
      fireEvent.click(screen.getByText('Create Agent'))

      await waitFor(() => {
        expect(
          screen.getByText('One or more selected roles no longer exist.'),
        ).toBeInTheDocument()
      })
      // Should still be on the form view, not the token view.
      expect(
        screen.queryByRole('dialog', { name: 'Agent Created' }),
      ).not.toBeInTheDocument()
    })

    it('refreshes agents list and closes drawer when Done is clicked', async () => {
      const createdAgent = createMockAgent({
        id: 99,
        agent_label: 'new-bot',
        roles: [{ role_key: 'frontend', role_label: 'Frontend Engineer' }],
      })
      createAgentMock.mockResolvedValue(
        createMockCreateAgentResponse({ agent_id: 99 }),
      )
      // First fetchAgents returns empty; after Done, the refresh returns the
      // new agent.
      fetchAgentsMock
        .mockResolvedValueOnce([])
        .mockResolvedValueOnce([createdAgent])

      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('+ New Agent')).toBeInTheDocument()
      })
      fireEvent.click(screen.getByText('+ New Agent'))

      fireEvent.change(screen.getByLabelText(/Agent Label/i), {
        target: { value: 'new-bot' },
      })
      fireEvent.click(screen.getByText('Frontend Engineer'))
      fireEvent.click(screen.getByText('Create Agent'))

      await waitFor(() => {
        expect(screen.getByText('Done')).toBeInTheDocument()
      })
      fireEvent.click(screen.getByText('Done'))

      await waitFor(() => {
        expect(fetchAgentsMock).toHaveBeenCalledTimes(2)
        expect(screen.getByText('new-bot')).toBeInTheDocument()
      })
      // Drawer should be closed.
      expect(
        screen.queryByRole('dialog', { name: 'Agent Created' }),
      ).not.toBeInTheDocument()
    })

    it('shows fallback guidance and selects token when clipboard fails', async () => {
      const writeText = vi.fn().mockRejectedValue(new Error('not allowed'))
      Object.assign(navigator, {
        clipboard: { writeText },
      })

      createAgentMock.mockResolvedValue(
        createMockCreateAgentResponse({
          api_token: 'ff_fail_copy',
        }),
      )
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('+ New Agent')).toBeInTheDocument()
      })
      fireEvent.click(screen.getByText('+ New Agent'))

      fireEvent.change(screen.getByLabelText(/Agent Label/i), {
        target: { value: 'my-bot' },
      })
      fireEvent.click(screen.getByText('Frontend Engineer'))
      fireEvent.click(screen.getByText('Create Agent'))

      await waitFor(() => {
        expect(screen.getByDisplayValue('ff_fail_copy')).toBeInTheDocument()
      })
      fireEvent.click(screen.getByText('Copy'))

      await waitFor(() => {
        expect(writeText).toHaveBeenCalledWith('ff_fail_copy')
        expect(
          screen.getByText(/Automatic copy failed/i),
        ).toBeInTheDocument()
      })
      // Should NOT show the "✓ Copied" success state.
      expect(screen.queryByText('✓ Copied')).not.toBeInTheDocument()
    })
  })

  describe('edit agent flow', () => {
    const frontendAgent = createMockAgent({
      id: 1,
      agent_label: 'frontend-bot',
      roles: [{ role_key: 'frontend', role_label: 'Frontend Engineer' }],
    })

    it('shows an Edit button for each agent row', async () => {
      fetchAgentsMock.mockResolvedValue([frontendAgent])
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('frontend-bot')).toBeInTheDocument()
      })
      expect(
        screen.getByRole('button', { name: 'Edit agent frontend-bot' }),
      ).toBeInTheDocument()
    })

    it('opens the edit drawer pre-populated with the agent label and roles', async () => {
      fetchAgentsMock.mockResolvedValue([frontendAgent])
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('frontend-bot')).toBeInTheDocument()
      })
      fireEvent.click(
        screen.getByRole('button', { name: 'Edit agent frontend-bot' }),
      )

      expect(
        screen.getByRole('dialog', { name: 'Edit Agent' }),
      ).toBeInTheDocument()
      expect(screen.getByDisplayValue('frontend-bot')).toBeInTheDocument()
      // The agent's frontend role (id 1) should be pre-checked.
      expect(
        screen.getByRole('checkbox', { name: /Frontend Engineer/ }),
      ).toBeChecked()
    })

    it('warns about unresolved role keys while preserving resolved role selection', async () => {
      const agentWithUnknownRole = createMockAgent({
        id: 2,
        agent_label: 'mixed-bot',
        roles: [
          { role_key: 'frontend', role_label: 'Frontend Engineer' },
          { role_key: 'design', role_label: 'Designer' },
        ],
      })
      fetchAgentsMock.mockResolvedValue([agentWithUnknownRole])
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('mixed-bot')).toBeInTheDocument()
      })
      fireEvent.click(
        screen.getByRole('button', { name: 'Edit agent mixed-bot' }),
      )

      expect(
        screen.getByRole('dialog', { name: 'Edit Agent' }),
      ).toBeInTheDocument()
      // The unresolved role key is surfaced in the warning.
      expect(
        screen.getByText(/Some agent roles are no longer available: design/),
      ).toBeInTheDocument()
      // The resolvable frontend role (id 1) is still pre-checked.
      expect(
        screen.getByRole('checkbox', { name: /Frontend Engineer/ }),
      ).toBeChecked()
    })

    it('calls updateAgent with correct arguments on submit', async () => {
      fetchAgentsMock.mockResolvedValue([frontendAgent])
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('frontend-bot')).toBeInTheDocument()
      })
      fireEvent.click(
        screen.getByRole('button', { name: 'Edit agent frontend-bot' }),
      )

      fireEvent.change(screen.getByDisplayValue('frontend-bot'), {
        target: { value: 'renamed-bot' },
      })
      fireEvent.click(screen.getByText('Save Changes'))

      await waitFor(() => {
        expect(updateAgentMock).toHaveBeenCalledWith(1, 'renamed-bot', [1])
      })
    })

    it('refreshes agents list and closes drawer after successful update', async () => {
      const updatedAgent = createMockAgent({
        id: 1,
        agent_label: 'renamed-bot',
        roles: [{ role_key: 'frontend', role_label: 'Frontend Engineer' }],
      })
      fetchAgentsMock
        .mockResolvedValueOnce([frontendAgent])
        .mockResolvedValueOnce([updatedAgent])

      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('frontend-bot')).toBeInTheDocument()
      })
      fireEvent.click(
        screen.getByRole('button', { name: 'Edit agent frontend-bot' }),
      )

      fireEvent.change(screen.getByDisplayValue('frontend-bot'), {
        target: { value: 'renamed-bot' },
      })
      fireEvent.click(screen.getByText('Save Changes'))

      await waitFor(() => {
        expect(fetchAgentsMock).toHaveBeenCalledTimes(2)
        expect(screen.getByText('renamed-bot')).toBeInTheDocument()
      })
      // Drawer should be closed.
      expect(
        screen.queryByRole('dialog', { name: 'Edit Agent' }),
      ).not.toBeInTheDocument()
    })

    it('shows error message when updateAgent rejects', async () => {
      updateAgentMock.mockRejectedValue(
        new Error('This agent no longer exists. Please refresh and try again.'),
      )
      fetchAgentsMock.mockResolvedValue([frontendAgent])
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('frontend-bot')).toBeInTheDocument()
      })
      fireEvent.click(
        screen.getByRole('button', { name: 'Edit agent frontend-bot' }),
      )

      fireEvent.change(screen.getByDisplayValue('frontend-bot'), {
        target: { value: 'renamed-bot' },
      })
      fireEvent.click(screen.getByText('Save Changes'))

      await waitFor(() => {
        expect(
          screen.getByText(
            'This agent no longer exists. Please refresh and try again.',
          ),
        ).toBeInTheDocument()
      })
      // Drawer stays open on error.
      expect(
        screen.getByRole('dialog', { name: 'Edit Agent' }),
      ).toBeInTheDocument()
    })

    it('validates that agent label is required', async () => {
      fetchAgentsMock.mockResolvedValue([frontendAgent])
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('frontend-bot')).toBeInTheDocument()
      })
      fireEvent.click(
        screen.getByRole('button', { name: 'Edit agent frontend-bot' }),
      )

      fireEvent.change(screen.getByDisplayValue('frontend-bot'), {
        target: { value: '   ' },
      })
      fireEvent.click(screen.getByText('Save Changes'))

      expect(
        screen.getByText('Please provide an agent label.'),
      ).toBeInTheDocument()
      expect(updateAgentMock).not.toHaveBeenCalled()
    })

    it('validates that at least one role is selected', async () => {
      fetchAgentsMock.mockResolvedValue([frontendAgent])
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('frontend-bot')).toBeInTheDocument()
      })
      fireEvent.click(
        screen.getByRole('button', { name: 'Edit agent frontend-bot' }),
      )

      // Uncheck the pre-selected frontend role.
      fireEvent.click(
        screen.getByRole('checkbox', { name: /Frontend Engineer/ }),
      )
      fireEvent.click(screen.getByText('Save Changes'))

      expect(
        screen.getByText('Please select at least one role.'),
      ).toBeInTheDocument()
      expect(updateAgentMock).not.toHaveBeenCalled()
    })
  })

  describe('delete agent flow', () => {
    const frontendAgent = createMockAgent({
      id: 1,
      agent_label: 'frontend-bot',
      roles: [{ role_key: 'frontend', role_label: 'Frontend Engineer' }],
    })

    it('shows a Delete button for each agent row', async () => {
      fetchAgentsMock.mockResolvedValue([frontendAgent])
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('frontend-bot')).toBeInTheDocument()
      })
      expect(
        screen.getByRole('button', { name: 'Delete agent frontend-bot' }),
      ).toBeInTheDocument()
    })

    it('opens the delete confirmation drawer when Delete is clicked', async () => {
      fetchAgentsMock.mockResolvedValue([frontendAgent])
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('frontend-bot')).toBeInTheDocument()
      })
      fireEvent.click(
        screen.getByRole('button', { name: 'Delete agent frontend-bot' }),
      )

      expect(
        screen.getByRole('dialog', { name: 'Delete Agent' }),
      ).toBeInTheDocument()
      expect(
        screen.getByText(/Are you sure you want to delete the agent/),
      ).toBeInTheDocument()
      // The label appears in both the table row and the confirmation drawer.
      expect(screen.getAllByText('frontend-bot')).toHaveLength(2)
    })

    it('calls deleteAgent with the correct id on confirm', async () => {
      fetchAgentsMock.mockResolvedValue([frontendAgent])
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('frontend-bot')).toBeInTheDocument()
      })
      fireEvent.click(
        screen.getByRole('button', { name: 'Delete agent frontend-bot' }),
      )
      fireEvent.click(screen.getByText('Confirm Delete'))

      await waitFor(() => {
        expect(deleteAgentMock).toHaveBeenCalledWith(1)
      })
    })

    it('refreshes agents list and closes drawer after successful delete', async () => {
      fetchAgentsMock
        .mockResolvedValueOnce([frontendAgent])
        .mockResolvedValueOnce([])

      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('frontend-bot')).toBeInTheDocument()
      })
      fireEvent.click(
        screen.getByRole('button', { name: 'Delete agent frontend-bot' }),
      )
      fireEvent.click(screen.getByText('Confirm Delete'))

      await waitFor(() => {
        expect(fetchAgentsMock).toHaveBeenCalledTimes(2)
      })
      // Drawer should be closed.
      expect(
        screen.queryByRole('dialog', { name: 'Delete Agent' }),
      ).not.toBeInTheDocument()
    })

    it('shows error message and keeps drawer open when deleteAgent rejects', async () => {
      deleteAgentMock.mockRejectedValue(
        new Error('This agent no longer exists. Please refresh and try again.'),
      )
      fetchAgentsMock.mockResolvedValue([frontendAgent])
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('frontend-bot')).toBeInTheDocument()
      })
      fireEvent.click(
        screen.getByRole('button', { name: 'Delete agent frontend-bot' }),
      )
      fireEvent.click(screen.getByText('Confirm Delete'))

      await waitFor(() => {
        expect(
          screen.getByText(
            'This agent no longer exists. Please refresh and try again.',
          ),
        ).toBeInTheDocument()
      })
      // Drawer stays open on error.
      expect(
        screen.getByRole('dialog', { name: 'Delete Agent' }),
      ).toBeInTheDocument()
    })
  })

  describe('new token flow', () => {
    const frontendAgent = createMockAgent({
      id: 1,
      agent_label: 'frontend-bot',
      roles: [{ role_key: 'frontend', role_label: 'Frontend Engineer' }],
    })

    it('shows a New Token button for each agent row', async () => {
      fetchAgentsMock.mockResolvedValue([frontendAgent])
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('frontend-bot')).toBeInTheDocument()
      })
      expect(
        screen.getByRole('button', { name: 'New token for agent frontend-bot' }),
      ).toBeInTheDocument()
    })

    it('opens the new-token drawer when New Token is clicked', async () => {
      fetchAgentsMock.mockResolvedValue([frontendAgent])
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('frontend-bot')).toBeInTheDocument()
      })
      fireEvent.click(
        screen.getByRole('button', { name: 'New token for agent frontend-bot' }),
      )

      expect(
        screen.getByRole('dialog', { name: 'New Agent Token' }),
      ).toBeInTheDocument()
      expect(
        screen.getByText(/Generate a new API token for the agent/),
      ).toBeInTheDocument()
      expect(screen.getByText('Generate Token')).toBeInTheDocument()
    })

    it('calls createAgentToken with the correct id on generate', async () => {
      fetchAgentsMock.mockResolvedValue([frontendAgent])
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('frontend-bot')).toBeInTheDocument()
      })
      fireEvent.click(
        screen.getByRole('button', { name: 'New token for agent frontend-bot' }),
      )
      fireEvent.click(screen.getByText('Generate Token'))

      await waitFor(() => {
        expect(createAgentTokenMock).toHaveBeenCalledWith(1)
      })
    })

    it('shows the token success view after generation', async () => {
      createAgentTokenMock.mockResolvedValue(
        createMockCreateAgentTokenResponse({
          agent_id: 1,
          api_token: 'ff_new_token_xyz',
        }),
      )
      fetchAgentsMock.mockResolvedValue([frontendAgent])
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('frontend-bot')).toBeInTheDocument()
      })
      fireEvent.click(
        screen.getByRole('button', { name: 'New token for agent frontend-bot' }),
      )
      fireEvent.click(screen.getByText('Generate Token'))

      await waitFor(() => {
        expect(
          screen.getByRole('dialog', { name: 'Token Created' }),
        ).toBeInTheDocument()
      })
      expect(screen.getByDisplayValue('ff_new_token_xyz')).toBeInTheDocument()
      expect(
        screen.getByText(/will not be shown again/i),
      ).toBeInTheDocument()
      expect(screen.getByText('Done')).toBeInTheDocument()
    })

    it('copies the generated token to clipboard when Copy is clicked', async () => {
      const writeText = vi.fn().mockResolvedValue(undefined)
      Object.assign(navigator, {
        clipboard: { writeText },
      })

      createAgentTokenMock.mockResolvedValue(
        createMockCreateAgentTokenResponse({
          agent_id: 1,
          api_token: 'ff_copy_new_token',
        }),
      )
      fetchAgentsMock.mockResolvedValue([frontendAgent])
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('frontend-bot')).toBeInTheDocument()
      })
      fireEvent.click(
        screen.getByRole('button', { name: 'New token for agent frontend-bot' }),
      )
      fireEvent.click(screen.getByText('Generate Token'))

      await waitFor(() => {
        expect(screen.getByDisplayValue('ff_copy_new_token')).toBeInTheDocument()
      })
      fireEvent.click(screen.getByText('Copy'))

      await waitFor(() => {
        expect(writeText).toHaveBeenCalledWith('ff_copy_new_token')
        expect(screen.getByText('✓ Copied')).toBeInTheDocument()
      })
    })

    it('shows error message and keeps drawer open when createAgentToken rejects', async () => {
      createAgentTokenMock.mockRejectedValue(
        new Error('This agent no longer exists. Please refresh and try again.'),
      )
      fetchAgentsMock.mockResolvedValue([frontendAgent])
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('frontend-bot')).toBeInTheDocument()
      })
      fireEvent.click(
        screen.getByRole('button', { name: 'New token for agent frontend-bot' }),
      )
      fireEvent.click(screen.getByText('Generate Token'))

      await waitFor(() => {
        expect(
          screen.getByText(
            'This agent no longer exists. Please refresh and try again.',
          ),
        ).toBeInTheDocument()
      })
      // Should still be on the confirmation view, not the token view.
      expect(
        screen.queryByRole('dialog', { name: 'Token Created' }),
      ).not.toBeInTheDocument()
    })
  })

  describe('revoke token flow', () => {
    const frontendAgent = createMockAgent({
      id: 1,
      agent_label: 'frontend-bot',
      roles: [{ role_key: 'frontend', role_label: 'Frontend Engineer' }],
    })

    it('shows a Revoke Token button for each agent row', async () => {
      fetchAgentsMock.mockResolvedValue([frontendAgent])
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('frontend-bot')).toBeInTheDocument()
      })
      expect(
        screen.getByRole('button', {
          name: 'Revoke token for agent frontend-bot',
        }),
      ).toBeInTheDocument()
    })

    it('opens the revoke confirmation drawer when Revoke Token is clicked', async () => {
      fetchAgentsMock.mockResolvedValue([frontendAgent])
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('frontend-bot')).toBeInTheDocument()
      })
      fireEvent.click(
        screen.getByRole('button', {
          name: 'Revoke token for agent frontend-bot',
        }),
      )

      expect(
        screen.getByRole('dialog', { name: 'Revoke Token' }),
      ).toBeInTheDocument()
      expect(
        screen.getByText(/Are you sure you want to revoke the API token/),
      ).toBeInTheDocument()
      // The label appears in both the table row and the confirmation drawer.
      expect(screen.getAllByText('frontend-bot')).toHaveLength(2)
    })

    it('calls removeAgentToken with the correct id on confirm', async () => {
      fetchAgentsMock.mockResolvedValue([frontendAgent])
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('frontend-bot')).toBeInTheDocument()
      })
      fireEvent.click(
        screen.getByRole('button', {
          name: 'Revoke token for agent frontend-bot',
        }),
      )
      fireEvent.click(screen.getByText('Confirm Revoke'))

      await waitFor(() => {
        expect(removeAgentTokenMock).toHaveBeenCalledWith(1)
      })
    })

    it('refreshes agents list and closes drawer after successful revoke', async () => {
      fetchAgentsMock
        .mockResolvedValueOnce([frontendAgent])
        .mockResolvedValueOnce([frontendAgent])

      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('frontend-bot')).toBeInTheDocument()
      })
      fireEvent.click(
        screen.getByRole('button', {
          name: 'Revoke token for agent frontend-bot',
        }),
      )
      fireEvent.click(screen.getByText('Confirm Revoke'))

      await waitFor(() => {
        expect(fetchAgentsMock).toHaveBeenCalledTimes(2)
      })
      // Drawer should be closed.
      expect(
        screen.queryByRole('dialog', { name: 'Revoke Token' }),
      ).not.toBeInTheDocument()
    })

    it('shows error message and keeps drawer open when removeAgentToken rejects', async () => {
      removeAgentTokenMock.mockRejectedValue(
        new Error('This agent no longer exists. Please refresh and try again.'),
      )
      fetchAgentsMock.mockResolvedValue([frontendAgent])
      renderWithRouter(<AgentsPage />)
      await waitFor(() => {
        expect(screen.getByText('frontend-bot')).toBeInTheDocument()
      })
      fireEvent.click(
        screen.getByRole('button', {
          name: 'Revoke token for agent frontend-bot',
        }),
      )
      fireEvent.click(screen.getByText('Confirm Revoke'))

      await waitFor(() => {
        expect(
          screen.getByText(
            'This agent no longer exists. Please refresh and try again.',
          ),
        ).toBeInTheDocument()
      })
      // Drawer stays open on error.
      expect(
        screen.getByRole('dialog', { name: 'Revoke Token' }),
      ).toBeInTheDocument()
    })
  })
})

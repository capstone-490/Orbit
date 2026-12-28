// Substantial AI assistance used; verified with frontend tests.
import { act, cleanup, render, renderHook, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  getPriorityActionSuggestions,
  getTask,
  listPriorityActions,
  updateTask,
} from '../api/tasks'
import DashboardAiCopilot from '../components/dashboard/DashboardAiCopilot'
import DashboardPriorityActions from '../components/dashboard/DashboardPriorityActions'
import {
  AI_PREFERENCE_KEY,
  SUGGESTION_CACHE_KEY,
  SUGGESTION_CACHE_TTL_MS,
  usePriorityActions,
} from '../hooks/usePriorityActions'
import { getDueBadge } from '../utils/dueBadge'

vi.mock('../api/tasks', () => ({
  getTask: vi.fn(),
  listPriorityActions: vi.fn(),
  getPriorityActionSuggestions: vi.fn(),
  updateTask: vi.fn(),
}))

const ACTIONS = [
  {
    task_id: '0195a1b2-c3d4-7e5f-8a9b-000000000003',
    client_id: '0195a1b2-c3d4-7e5f-8a9b-000000000104',
    client_name: 'John Doe',
    title: 'Missing signature on compliance document',
    due_date: '2026-11-09',
    priority: 'high',
    task_status: 'in_progress',
    urgency: 'overdue',
    days_until_due: -1,
    urgency_reason: 'Overdue by 1 day',
  },
  {
    task_id: '0195a1b2-c3d4-7e5f-8a9b-000000000002',
    client_id: '0195a1b2-c3d4-7e5f-8a9b-000000000104',
    client_name: 'John Doe',
    title: 'Send educational documents',
    due_date: '2026-11-11',
    priority: 'medium',
    task_status: 'todo',
    urgency: 'due_soon',
    days_until_due: 1,
    urgency_reason: 'Due tomorrow',
  },
  {
    task_id: '0195a1b2-c3d4-7e5f-8a9b-000000000001',
    client_id: '0195a1b2-c3d4-7e5f-8a9b-000000000103',
    client_name: 'Sara',
    title: 'Complete application document',
    due_date: '2026-11-17',
    priority: 'high',
    task_status: 'todo',
    urgency: 'high_priority',
    days_until_due: 7,
    urgency_reason: 'High priority, due in 7 days',
  },
]

const TASK_3 = ACTIONS[0].task_id
const TASK_2 = ACTIONS[1].task_id
const TASK_1 = ACTIONS[2].task_id

const SUGGESTION = { task_id: TASK_2, text: 'Email the tax documents today.' }

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
  vi.restoreAllMocks()
  window.sessionStorage.clear()
  window.localStorage.clear()
})

function renderPriorityActions(props = {}) {
  return render(
    <MemoryRouter>
      <DashboardPriorityActions
        actions={ACTIONS}
        total={3}
        loading={false}
        error=""
        onRetry={vi.fn()}
        onComplete={vi.fn().mockResolvedValue(undefined)}
        {...props}
      />
    </MemoryRouter>,
  )
}

describe('DashboardPriorityActions', () => {
  it('lists urgent follow-ups in API order with due badges', () => {
    renderPriorityActions()
    const items = screen.getAllByRole('listitem')
    expect(items).toHaveLength(3)
    expect(
      within(items[0]).getByText('Missing signature on compliance document'),
    ).toBeInTheDocument()
    expect(within(items[0]).getByText('OVERDUE')).toBeInTheDocument()
    expect(items[0]).toHaveClass('tone-overdue')
    expect(within(items[1]).getByText('TOMORROW')).toBeInTheDocument()
    expect(within(items[2]).getByText('NOV 17')).toBeInTheDocument()
  })

  it('shows the client, reason, priority and status', () => {
    renderPriorityActions()
    const items = screen.getAllByRole('listitem')
    expect(items[0]).toHaveTextContent('John Doe · Overdue by 1 day')
    expect(within(items[0]).getByText('High')).toHaveClass('followup-pill', 'priority-high')
    expect(within(items[0]).getByText('In Progress')).toHaveClass('status-in-progress')
    expect(within(items[1]).getByText('Medium')).toHaveClass('priority-medium')
    expect(within(items[1]).getByText('Pending')).toHaveClass('status-pending')
  })

  it('links to all follow-ups with the urgent total', () => {
    renderPriorityActions({ total: 8 })
    expect(screen.getByRole('link', { name: 'View all follow-ups (8)' })).toHaveAttribute(
      'href',
      '/follow-ups',
    )
  })

  it('shows a loading state', () => {
    renderPriorityActions({ loading: true, actions: [] })
    expect(screen.getByRole('status')).toHaveTextContent('Loading urgent follow-ups…')
    expect(screen.queryByRole('link')).not.toBeInTheDocument()
  })

  it('shows an empty state', () => {
    renderPriorityActions({ actions: [], total: 0 })
    expect(screen.getByText("No urgent follow-ups. You're all caught up.")).toBeInTheDocument()
    expect(screen.queryByRole('link')).not.toBeInTheDocument()
  })

  it('shows an error with a working retry button', async () => {
    const onRetry = vi.fn()
    const user = userEvent.setup()
    renderPriorityActions({ actions: [], error: 'Could not load urgent follow-ups.', onRetry })
    const alert = screen.getByRole('alert')
    expect(alert).toHaveTextContent('Could not load urgent follow-ups.')
    await user.click(within(alert).getByRole('button', { name: 'Try again' }))
    expect(onRetry).toHaveBeenCalledTimes(1)
  })

  it('completes a follow-up when its checkbox is ticked', async () => {
    const onComplete = vi.fn().mockResolvedValue(undefined)
    const user = userEvent.setup()
    renderPriorityActions({ onComplete })
    await user.click(
      screen.getByRole('checkbox', {
        name: 'Mark "Missing signature on compliance document" as completed',
      }),
    )
    expect(onComplete).toHaveBeenCalledWith(TASK_3)
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('disables the checkbox while the update is in progress', async () => {
    let finish
    const onComplete = vi.fn(() => new Promise((resolve) => (finish = resolve)))
    const user = userEvent.setup()
    renderPriorityActions({ onComplete })
    const checkbox = screen.getAllByRole('checkbox')[1]
    await user.click(checkbox)
    expect(checkbox).toBeDisabled()
    await act(async () => finish())
    expect(checkbox).not.toBeDisabled()
  })

  it('shows an error when completing a follow-up fails', async () => {
    const onComplete = vi.fn().mockRejectedValue(new Error('Server error'))
    const user = userEvent.setup()
    renderPriorityActions({ onComplete })
    await user.click(screen.getAllByRole('checkbox')[0])
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Could not update follow-up. Please try again.',
    )
    expect(screen.getAllByRole('listitem')).toHaveLength(3)
  })

  it.each([
    [{ urgency: 'overdue', days_until_due: -2 }, 'OVERDUE', 'overdue'],
    [{ urgency: 'due_soon', days_until_due: 0 }, 'TODAY', 'today'],
    [{ urgency: 'due_soon', days_until_due: 1 }, 'TOMORROW', 'upcoming'],
    [{ urgency: 'high_priority', days_until_due: 6, due_date: '2026-11-17' }, 'NOV 17', 'upcoming'],
  ])('labels %o as %s with the %s colour', (action, label, tone) => {
    expect(getDueBadge(action)).toEqual({ label, tone })
  })
})

function renderCopilot(props = {}) {
  return render(
    <DashboardAiCopilot
      actions={ACTIONS}
      actionsLoading={false}
      aiStatus="available"
      aiEnabled
      suggestions={[]}
      onToggleAi={vi.fn()}
      onApprove={vi.fn().mockResolvedValue(undefined)}
      onDismiss={vi.fn()}
      onRefresh={vi.fn()}
      {...props}
    />,
  )
}

describe('DashboardAiCopilot', () => {
  it('shows each suggestion with the follow-up it refers to', () => {
    renderCopilot({ suggestions: [SUGGESTION] })
    const item = screen.getByRole('listitem')
    expect(item).toHaveTextContent('Suggested next step')
    expect(item).toHaveTextContent('Send educational documents')
    expect(item).toHaveTextContent('Email the tax documents today.')
    expect(item).toHaveTextContent('John Doe')
  })

  it('still shows a suggestion whose follow-up is not in the visible list', () => {
    renderCopilot({ suggestions: [{ task_id: 'unknown-id', text: 'Call the client.' }] })
    expect(screen.getByRole('listitem')).toHaveTextContent('Call the client.')
  })

  it('shows a loading state while suggestions are generated', () => {
    renderCopilot({ aiStatus: 'loading' })
    expect(screen.getByRole('status')).toHaveTextContent('Generating suggestions…')
  })

  it('explains when AI is not set up on the server', () => {
    renderCopilot({ aiStatus: 'disabled' })
    expect(
      screen.getByText('AI suggestions are not set up for this workspace.'),
    ).toBeInTheDocument()
  })

  it('shows the AI switch as on and lets the advisor turn it off', async () => {
    const onToggleAi = vi.fn()
    const user = userEvent.setup()
    renderCopilot({ suggestions: [SUGGESTION], onToggleAi })
    const toggle = screen.getByRole('switch', { name: 'AI suggestions' })
    expect(toggle).toBeChecked()
    expect(screen.getByText('On')).toBeInTheDocument()
    await user.click(toggle)
    expect(onToggleAi).toHaveBeenCalledWith(false)
  })

  it('shows no suggestions or refresh button while the advisor has AI off', async () => {
    const onToggleAi = vi.fn()
    const user = userEvent.setup()
    renderCopilot({ aiEnabled: false, aiStatus: 'off', suggestions: [SUGGESTION], onToggleAi })
    expect(screen.getByText(/AI suggestions are off/)).toBeInTheDocument()
    expect(screen.queryByText('Email the tax documents today.')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Refresh AI suggestions' })).not.toBeInTheDocument()
    const toggle = screen.getByRole('switch', { name: 'AI suggestions' })
    expect(toggle).not.toBeChecked()
    await user.click(toggle)
    expect(onToggleAi).toHaveBeenCalledWith(true)
  })

  it('explains when AI is unavailable', () => {
    renderCopilot({ aiStatus: 'unavailable' })
    expect(screen.getByText(/AI suggestions are unavailable right now/)).toBeInTheDocument()
  })

  it('shows an empty state when AI has no suggestions', () => {
    renderCopilot({ suggestions: [] })
    expect(screen.getByText('No suggestions right now.')).toBeInTheDocument()
  })

  it('approves a suggestion with its task id and text', async () => {
    const onApprove = vi.fn().mockResolvedValue(undefined)
    const user = userEvent.setup()
    renderCopilot({ suggestions: [SUGGESTION], onApprove })
    await user.click(screen.getByRole('button', { name: '✓ Approve' }))
    expect(onApprove).toHaveBeenCalledWith(TASK_2, 'Email the tax documents today.')
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('disables both buttons while an approval is saving', async () => {
    let finish
    const onApprove = vi.fn(() => new Promise((resolve) => (finish = resolve)))
    const user = userEvent.setup()
    renderCopilot({ suggestions: [SUGGESTION], onApprove })
    await user.click(screen.getByRole('button', { name: '✓ Approve' }))
    expect(screen.getByRole('button', { name: 'Saving…' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Dismiss' })).toBeDisabled()
    await act(async () => finish())
    expect(screen.getByRole('button', { name: '✓ Approve' })).not.toBeDisabled()
  })

  it('shows an error when approving fails', async () => {
    const onApprove = vi.fn().mockRejectedValue(new Error('Server error'))
    const user = userEvent.setup()
    renderCopilot({ suggestions: [SUGGESTION], onApprove })
    await user.click(screen.getByRole('button', { name: '✓ Approve' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Could not save the suggestion. Please try again.',
    )
  })

  it('dismisses a suggestion', async () => {
    const onDismiss = vi.fn()
    const user = userEvent.setup()
    renderCopilot({ suggestions: [SUGGESTION], onDismiss })
    await user.click(screen.getByRole('button', { name: 'Dismiss' }))
    expect(onDismiss).toHaveBeenCalledWith(TASK_2)
  })

  it('shows an approved suggestion as saved, without approve or dismiss buttons', () => {
    renderCopilot({ suggestions: [{ ...SUGGESTION, approved: true }] })
    expect(screen.getByText('✓ Saved to follow-up notes')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: '✓ Approve' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Dismiss' })).not.toBeInTheDocument()
  })

  it('refreshes suggestions on request', async () => {
    const onRefresh = vi.fn()
    const user = userEvent.setup()
    renderCopilot({ suggestions: [SUGGESTION], onRefresh })
    await user.click(screen.getByRole('button', { name: 'Refresh AI suggestions' }))
    expect(onRefresh).toHaveBeenCalledTimes(1)
  })

  it('offers a refresh when AI is unavailable', () => {
    renderCopilot({ aiStatus: 'unavailable' })
    expect(screen.getByRole('button', { name: 'Refresh AI suggestions' })).toBeInTheDocument()
  })

  it.each(['disabled', 'loading'])('hides the refresh button when AI is %s', (aiStatus) => {
    renderCopilot({ aiStatus })
    expect(screen.queryByRole('button', { name: 'Refresh AI suggestions' })).not.toBeInTheDocument()
  })
})

describe('usePriorityActions', () => {
  it('loads urgent follow-ups and AI suggestions', async () => {
    listPriorityActions.mockResolvedValue({ items: ACTIONS, total: 3 })
    getPriorityActionSuggestions.mockResolvedValue({
      status: 'available',
      suggestions: [{ follow_up_id: TASK_3, text: 'Send the signature request.' }],
    })
    const { result } = renderHook(() => usePriorityActions())
    expect(result.current.loading).toBe(true)
    await waitFor(() => expect(result.current.loading).toBe(false))
    await waitFor(() => expect(result.current.aiStatus).toBe('available'))
    expect(result.current.actions).toHaveLength(3)
    expect(result.current.total).toBe(3)
    expect(result.current.suggestions).toEqual([
      { task_id: TASK_3, text: 'Send the signature request.' },
    ])
    expect(listPriorityActions).toHaveBeenCalledWith(
      expect.objectContaining({ limit: 5, signal: expect.any(AbortSignal) }),
    )
  })

  it('treats a failed AI request as unavailable without failing the list', async () => {
    listPriorityActions.mockResolvedValue({ items: ACTIONS, total: 3 })
    getPriorityActionSuggestions.mockRejectedValue(new Error('Network down'))
    const { result } = renderHook(() => usePriorityActions())
    await waitFor(() => expect(result.current.aiStatus).toBe('unavailable'))
    await waitFor(() => expect(result.current.loading).toBe(false))
    expect(result.current.error).toBe('')
    expect(result.current.actions).toHaveLength(3)
  })

  it('reports an error and reloads on retry', async () => {
    listPriorityActions
      .mockRejectedValueOnce(new Error('Server error'))
      .mockResolvedValueOnce({ items: ACTIONS, total: 3 })
    getPriorityActionSuggestions.mockResolvedValue({ status: 'disabled', suggestions: [] })
    const { result } = renderHook(() => usePriorityActions())
    await waitFor(() => expect(result.current.error).toBe('Could not load urgent follow-ups.'))
    act(() => result.current.retry())
    await waitFor(() => expect(result.current.actions).toHaveLength(3))
    expect(result.current.error).toBe('')
    expect(listPriorityActions).toHaveBeenCalledTimes(2)
  })

  it('marks a follow-up completed and removes it from the list', async () => {
    listPriorityActions.mockResolvedValue({ items: ACTIONS, total: 3 })
    getPriorityActionSuggestions.mockResolvedValue({
      status: 'available',
      suggestions: [{ follow_up_id: TASK_3, text: 'Send the signature request.' }],
    })
    updateTask.mockResolvedValue({ id: TASK_3, task_status: 'completed' })
    const { result } = renderHook(() => usePriorityActions())
    await waitFor(() => expect(result.current.aiStatus).toBe('available'))
    await waitFor(() => expect(result.current.actions).toHaveLength(3))
    await act(() => result.current.completeAction(TASK_3))
    expect(updateTask).toHaveBeenCalledWith(TASK_3, { task_status: 'completed' })
    expect(result.current.actions.map((action) => action.task_id)).toEqual([TASK_2, TASK_1])
    expect(result.current.total).toBe(2)
    expect(result.current.suggestions).toEqual([])
  })

  it('keeps the follow-up in the list when completing it fails', async () => {
    listPriorityActions.mockResolvedValue({ items: ACTIONS, total: 3 })
    getPriorityActionSuggestions.mockResolvedValue({ status: 'disabled', suggestions: [] })
    updateTask.mockRejectedValue(new Error('Server error'))
    const { result } = renderHook(() => usePriorityActions())
    await waitFor(() => expect(result.current.actions).toHaveLength(3))
    await expect(act(() => result.current.completeAction(TASK_3))).rejects.toThrow('Server error')
    expect(result.current.actions).toHaveLength(3)
    expect(result.current.total).toBe(3)
  })

  it('approves a suggestion by appending it to the follow-up description', async () => {
    listPriorityActions.mockResolvedValue({ items: ACTIONS, total: 3 })
    getPriorityActionSuggestions.mockResolvedValue({
      status: 'available',
      suggestions: [{ follow_up_id: TASK_2, text: SUGGESTION.text }],
    })
    getTask.mockResolvedValue({ id: TASK_2, description: 'Called client on Monday.', version: 2 })
    updateTask.mockResolvedValue({ id: TASK_2, version: 3 })
    const { result } = renderHook(() => usePriorityActions())
    await waitFor(() => expect(result.current.suggestions).toHaveLength(1))
    await act(() => result.current.approveSuggestion(TASK_2, SUGGESTION.text))
    expect(getTask).toHaveBeenCalledWith(TASK_2)
    expect(updateTask).toHaveBeenCalledWith(TASK_2, {
      description:
        'Called client on Monday.\n\nAI-suggested next step (approved): Email the tax documents today.',
      expected_version: 2,
    })
    expect(result.current.suggestions[0].approved).toBe(true)
  })

  it('approves a suggestion on a follow-up with no notes yet', async () => {
    listPriorityActions.mockResolvedValue({ items: ACTIONS, total: 3 })
    getPriorityActionSuggestions.mockResolvedValue({
      status: 'available',
      suggestions: [{ follow_up_id: TASK_2, text: SUGGESTION.text }],
    })
    getTask.mockResolvedValue({ id: TASK_2, description: null, version: 1 })
    updateTask.mockResolvedValue({ id: TASK_2, version: 2 })
    const { result } = renderHook(() => usePriorityActions())
    await waitFor(() => expect(result.current.suggestions).toHaveLength(1))
    await act(() => result.current.approveSuggestion(TASK_2, SUGGESTION.text))
    expect(updateTask).toHaveBeenCalledWith(TASK_2, {
      description: 'AI-suggested next step (approved): Email the tax documents today.',
      expected_version: 1,
    })
  })

  it('does not mark a suggestion approved when saving fails', async () => {
    listPriorityActions.mockResolvedValue({ items: ACTIONS, total: 3 })
    getPriorityActionSuggestions.mockResolvedValue({
      status: 'available',
      suggestions: [{ follow_up_id: TASK_2, text: SUGGESTION.text }],
    })
    getTask.mockResolvedValue({ id: TASK_2, description: '', version: 1 })
    updateTask.mockRejectedValue(new Error('Server error'))
    const { result } = renderHook(() => usePriorityActions())
    await waitFor(() => expect(result.current.suggestions).toHaveLength(1))
    await expect(
      act(() => result.current.approveSuggestion(TASK_2, SUGGESTION.text)),
    ).rejects.toThrow('Server error')
    expect(result.current.suggestions[0].approved).toBeUndefined()
  })

  it('dismisses a suggestion without calling the API', async () => {
    listPriorityActions.mockResolvedValue({ items: ACTIONS, total: 3 })
    getPriorityActionSuggestions.mockResolvedValue({
      status: 'available',
      suggestions: [{ follow_up_id: TASK_2, text: SUGGESTION.text }],
    })
    const { result } = renderHook(() => usePriorityActions())
    await waitFor(() => expect(result.current.suggestions).toHaveLength(1))
    act(() => result.current.dismissSuggestion(TASK_2))
    expect(result.current.suggestions).toEqual([])
    expect(updateTask).not.toHaveBeenCalled()
  })

  it('reuses cached suggestions when the dashboard is opened again', async () => {
    listPriorityActions.mockResolvedValue({ items: ACTIONS, total: 3 })
    getPriorityActionSuggestions.mockResolvedValue({
      status: 'available',
      suggestions: [{ follow_up_id: TASK_2, text: SUGGESTION.text }],
    })
    const first = renderHook(() => usePriorityActions())
    await waitFor(() => expect(first.result.current.suggestions).toHaveLength(1))
    first.unmount()
    const second = renderHook(() => usePriorityActions())
    await waitFor(() => expect(second.result.current.aiStatus).toBe('available'))
    expect(second.result.current.suggestions).toEqual([SUGGESTION])
    expect(getPriorityActionSuggestions).toHaveBeenCalledTimes(1)
  })

  it('regenerates suggestions once the cache is older than ten minutes', async () => {
    listPriorityActions.mockResolvedValue({ items: ACTIONS, total: 3 })
    getPriorityActionSuggestions.mockResolvedValue({
      status: 'available',
      suggestions: [{ follow_up_id: TASK_2, text: SUGGESTION.text }],
    })
    const start = Date.now()
    const now = vi.spyOn(Date, 'now').mockReturnValue(start)
    const first = renderHook(() => usePriorityActions())
    await waitFor(() => expect(first.result.current.suggestions).toHaveLength(1))
    first.unmount()
    now.mockReturnValue(start + SUGGESTION_CACHE_TTL_MS + 1)
    const second = renderHook(() => usePriorityActions())
    await waitFor(() => expect(getPriorityActionSuggestions).toHaveBeenCalledTimes(2))
    await waitFor(() => expect(second.result.current.aiStatus).toBe('available'))
  })

  it('regenerates suggestions when the urgent list has changed', async () => {
    listPriorityActions.mockResolvedValueOnce({ items: ACTIONS, total: 3 })
    getPriorityActionSuggestions.mockResolvedValue({
      status: 'available',
      suggestions: [{ follow_up_id: TASK_2, text: SUGGESTION.text }],
    })
    const first = renderHook(() => usePriorityActions())
    await waitFor(() => expect(first.result.current.suggestions).toHaveLength(1))
    first.unmount()
    listPriorityActions.mockResolvedValueOnce({ items: ACTIONS.slice(0, 2), total: 2 })
    renderHook(() => usePriorityActions())
    await waitFor(() => expect(getPriorityActionSuggestions).toHaveBeenCalledTimes(2))
  })

  it('does not reuse suggestions cached for a different set of follow-ups', async () => {
    window.sessionStorage.setItem(
      SUGGESTION_CACHE_KEY,
      JSON.stringify({
        savedAt: Date.now(),
        actionKeys: ['["other-id","Other","2026-11-01","high","todo"]'],
        status: 'available',
        suggestions: [{ task_id: 'other-id', text: "Someone else's suggestion." }],
        dismissedIds: [],
      }),
    )
    listPriorityActions.mockResolvedValue({ items: ACTIONS, total: 3 })
    getPriorityActionSuggestions.mockResolvedValue({
      status: 'available',
      suggestions: [{ follow_up_id: TASK_2, text: SUGGESTION.text }],
    })
    const { result } = renderHook(() => usePriorityActions())
    await waitFor(() => expect(result.current.suggestions).toEqual([SUGGESTION]))
    expect(getPriorityActionSuggestions).toHaveBeenCalledTimes(1)
  })

  it('keeps a dismissed suggestion hidden when the dashboard is opened again', async () => {
    listPriorityActions.mockResolvedValue({ items: ACTIONS, total: 3 })
    getPriorityActionSuggestions.mockResolvedValue({
      status: 'available',
      suggestions: [
        { follow_up_id: TASK_2, text: SUGGESTION.text },
        { follow_up_id: TASK_3, text: 'Send the signature request.' },
      ],
    })
    const first = renderHook(() => usePriorityActions())
    await waitFor(() => expect(first.result.current.suggestions).toHaveLength(2))
    act(() => first.result.current.dismissSuggestion(TASK_2))
    first.unmount()
    const second = renderHook(() => usePriorityActions())
    await waitFor(() => expect(second.result.current.aiStatus).toBe('available'))
    expect(second.result.current.suggestions.map((s) => s.task_id)).toEqual([TASK_3])
  })

  it('keeps dismissed follow-ups hidden when suggestions are regenerated', async () => {
    listPriorityActions.mockResolvedValueOnce({ items: ACTIONS, total: 3 })
    getPriorityActionSuggestions.mockResolvedValue({
      status: 'available',
      suggestions: [{ follow_up_id: TASK_2, text: SUGGESTION.text }],
    })
    const first = renderHook(() => usePriorityActions())
    await waitFor(() => expect(first.result.current.suggestions).toHaveLength(1))
    act(() => first.result.current.dismissSuggestion(TASK_2))
    first.unmount()
    listPriorityActions.mockResolvedValueOnce({ items: ACTIONS.slice(0, 2), total: 2 })
    const second = renderHook(() => usePriorityActions())
    await waitFor(() => expect(getPriorityActionSuggestions).toHaveBeenCalledTimes(2))
    await waitFor(() => expect(second.result.current.aiStatus).toBe('available'))
    expect(second.result.current.suggestions).toEqual([])
  })

  it('keeps an approved suggestion marked as saved when the dashboard is opened again', async () => {
    listPriorityActions.mockResolvedValue({ items: ACTIONS, total: 3 })
    getPriorityActionSuggestions.mockResolvedValue({
      status: 'available',
      suggestions: [{ follow_up_id: TASK_2, text: SUGGESTION.text }],
    })
    getTask.mockResolvedValue({ id: TASK_2, description: '', version: 1 })
    updateTask.mockResolvedValue({ id: TASK_2, version: 2 })
    const first = renderHook(() => usePriorityActions())
    await waitFor(() => expect(first.result.current.suggestions).toHaveLength(1))
    await act(() => first.result.current.approveSuggestion(TASK_2, SUGGESTION.text))
    first.unmount()
    const second = renderHook(() => usePriorityActions())
    await waitFor(() => expect(second.result.current.aiStatus).toBe('available'))
    expect(second.result.current.suggestions[0].approved).toBe(true)
    expect(getPriorityActionSuggestions).toHaveBeenCalledTimes(1)
  })

  it('refresh ignores the cache and brings back dismissed follow-ups', async () => {
    listPriorityActions.mockResolvedValue({ items: ACTIONS, total: 3 })
    getPriorityActionSuggestions.mockResolvedValue({
      status: 'available',
      suggestions: [{ follow_up_id: TASK_2, text: SUGGESTION.text }],
    })
    const { result } = renderHook(() => usePriorityActions())
    await waitFor(() => expect(result.current.suggestions).toHaveLength(1))
    act(() => result.current.dismissSuggestion(TASK_2))
    expect(result.current.suggestions).toEqual([])
    act(() => result.current.refreshSuggestions())
    await waitFor(() => expect(getPriorityActionSuggestions).toHaveBeenCalledTimes(2))
    await waitFor(() => expect(result.current.suggestions).toEqual([SUGGESTION]))
  })

  it('completing a follow-up does not regenerate the other suggestions', async () => {
    listPriorityActions.mockResolvedValue({ items: ACTIONS, total: 3 })
    getPriorityActionSuggestions.mockResolvedValue({
      status: 'available',
      suggestions: [
        { follow_up_id: TASK_2, text: SUGGESTION.text },
        { follow_up_id: TASK_3, text: 'Send the signature request.' },
      ],
    })
    updateTask.mockResolvedValue({ id: TASK_3, task_status: 'completed' })
    const { result } = renderHook(() => usePriorityActions())
    await waitFor(() => expect(result.current.suggestions).toHaveLength(2))
    await act(() => result.current.completeAction(TASK_3))
    await waitFor(() => expect(result.current.suggestions).toEqual([SUGGESTION]))
    expect(getPriorityActionSuggestions).toHaveBeenCalledTimes(1)
  })

  it('does not cache suggestions while AI is turned off', async () => {
    listPriorityActions.mockResolvedValue({ items: ACTIONS, total: 3 })
    getPriorityActionSuggestions.mockResolvedValue({ status: 'disabled', suggestions: [] })
    const { result } = renderHook(() => usePriorityActions())
    await waitFor(() => expect(result.current.aiStatus).toBe('disabled'))
    expect(window.sessionStorage.getItem(SUGGESTION_CACHE_KEY)).toBeNull()
  })

  it('skips AI suggestions when the urgent list fails to load', async () => {
    listPriorityActions.mockRejectedValue(new Error('Server error'))
    const { result } = renderHook(() => usePriorityActions())
    await waitFor(() => expect(result.current.aiStatus).toBe('unavailable'))
    expect(getPriorityActionSuggestions).not.toHaveBeenCalled()
  })

  it('regenerates suggestions when a follow-up changes but its id stays the same', async () => {
    listPriorityActions.mockResolvedValueOnce({ items: ACTIONS, total: 3 })
    getPriorityActionSuggestions.mockResolvedValue({
      status: 'available',
      suggestions: [{ follow_up_id: TASK_2, text: SUGGESTION.text }],
    })
    const first = renderHook(() => usePriorityActions())
    await waitFor(() => expect(first.result.current.suggestions).toHaveLength(1))
    first.unmount()
    const moved = ACTIONS.map((action) =>
      action.task_id === TASK_2 ? { ...action, due_date: '2026-11-20', priority: 'low' } : action,
    )
    listPriorityActions.mockResolvedValueOnce({ items: moved, total: 3 })
    renderHook(() => usePriorityActions())
    await waitFor(() => expect(getPriorityActionSuggestions).toHaveBeenCalledTimes(2))
  })

  it('does not call the AI when the advisor has turned it off', async () => {
    window.localStorage.setItem(AI_PREFERENCE_KEY, 'false')
    listPriorityActions.mockResolvedValue({ items: ACTIONS, total: 3 })
    const { result } = renderHook(() => usePriorityActions())
    await waitFor(() => expect(result.current.loading).toBe(false))
    expect(result.current.aiStatus).toBe('off')
    expect(result.current.aiEnabled).toBe(false)
    expect(result.current.actions).toHaveLength(3)
    expect(getPriorityActionSuggestions).not.toHaveBeenCalled()
  })

  it('remembers the AI choice and loads suggestions when turned back on', async () => {
    listPriorityActions.mockResolvedValue({ items: ACTIONS, total: 3 })
    getPriorityActionSuggestions.mockResolvedValue({
      status: 'available',
      suggestions: [{ follow_up_id: TASK_2, text: SUGGESTION.text }],
    })
    const { result } = renderHook(() => usePriorityActions())
    await waitFor(() => expect(result.current.suggestions).toHaveLength(1))
    act(() => result.current.setAiEnabled(false))
    await waitFor(() => expect(result.current.aiStatus).toBe('off'))
    expect(result.current.suggestions).toEqual([])
    expect(window.localStorage.getItem(AI_PREFERENCE_KEY)).toBe('false')
    act(() => result.current.setAiEnabled(true))
    await waitFor(() => expect(result.current.suggestions).toEqual([SUGGESTION]))
    expect(window.localStorage.getItem(AI_PREFERENCE_KEY)).toBe('true')
  })
})

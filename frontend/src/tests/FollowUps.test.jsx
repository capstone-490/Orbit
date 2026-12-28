// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import { listClients } from '../api/clients'
import { createTask, listTasks, updateTask } from '../api/tasks'
import { dateInputToAwareIso } from '../constants/enums'
import FollowUps from '../pages/FollowUps'

vi.mock('../api/clients', () => ({
  listClients: vi.fn(),
}))
vi.mock('../api/tasks', () => ({
  listTasks: vi.fn(),
  createTask: vi.fn(),
  updateTask: vi.fn(),
}))

function localDateKey(date = new Date()) {
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${date.getFullYear()}-${month}-${day}`
}

const today = localDateKey()
const addDays = (days) => {
  const date = new Date(`${today}T12:00:00`)
  date.setDate(date.getDate() + days)
  return localDateKey(date)
}

const CLIENT_1 = '0195a1b2-c3d4-7e5f-8a9b-000000000001'
const CLIENT_2 = '0195a1b2-c3d4-7e5f-8a9b-000000000002'
const FOLLOW_UP_1 = '0195a1b2-c3d4-7e5f-8a9b-200000000001'
const FOLLOW_UP_2 = '0195a1b2-c3d4-7e5f-8a9b-200000000002'
const FOLLOW_UP_3 = '0195a1b2-c3d4-7e5f-8a9b-200000000003'

const clients = [
  {
    id: CLIENT_1,
    display_name: 'Alice Smith',
    email: 'alice@example.com',
    phone: '416-555-0101',
    onboarding_stage: 'financial_plan',
  },
  {
    id: CLIENT_2,
    display_name: 'Bob Jones',
    email: 'bob@example.com',
    phone: '416-555-0102',
    onboarding_stage: 'tax_education',
  },
]

const followUps = [
  {
    id: FOLLOW_UP_1,
    client_id: CLIENT_1,
    client_display_name: 'Alice Smith',
    title: 'Review overdue proposal',
    onboarding_stage: 'financial_plan',
    due_at: dateInputToAwareIso(addDays(-1)),
    priority: 'high',
    task_status: 'todo',
    description: null,
    version: 1,
  },
  {
    id: FOLLOW_UP_2,
    client_id: CLIENT_2,
    client_display_name: 'Bob Jones',
    title: 'Send meeting summary',
    onboarding_stage: 'tax_education',
    due_at: dateInputToAwareIso(today),
    priority: 'medium',
    task_status: 'in_progress',
    description: null,
    version: 1,
  },
  {
    id: FOLLOW_UP_3,
    client_id: CLIENT_1,
    client_display_name: 'Alice Smith',
    title: 'Prepare insurance options',
    onboarding_stage: 'insurance_education',
    due_at: dateInputToAwareIso(addDays(4)),
    priority: 'low',
    task_status: 'todo',
    description: null,
    version: 1,
  },
]

async function renderLoaded(data = followUps) {
  listTasks.mockResolvedValue(data)
  listClients.mockResolvedValue(clients)
  render(<FollowUps />)
  if (data.length > 0) {
    await screen.findByText('Review overdue proposal')
  } else {
    await screen.findByText('No follow-ups match your filters.')
  }
}

beforeEach(() => {
  vi.clearAllMocks()
})

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

describe('FollowUps', () => {
  it('shows a loading state and then displays records with summary counts', async () => {
    let resolveFollowUps
    listTasks.mockReturnValue(
      new Promise((resolve) => {
        resolveFollowUps = resolve
      }),
    )
    listClients.mockResolvedValue(clients)

    render(<FollowUps />)
    expect(screen.getByRole('status')).toHaveTextContent('Loading follow-ups...')

    resolveFollowUps(followUps)
    expect(await screen.findByText('Review overdue proposal')).toBeInTheDocument()

    const summary = screen.getByRole('region', { name: 'Follow-up summary' })
    expect(within(summary).getByText('Overdue outreach').parentElement).toHaveTextContent('1')
    expect(within(summary).getByText('Due today').parentElement).toHaveTextContent('1')
    expect(within(summary).getByText('Upcoming').parentElement).toHaveTextContent('1')
  })

  it('filters records by client, reason, and stage search text', async () => {
    await renderLoaded()
    fireEvent.change(screen.getByRole('textbox', { name: 'Filter follow-ups' }), {
      target: { value: 'tax' },
    })
    expect(screen.getByText('Send meeting summary')).toBeInTheDocument()
    expect(screen.queryByText('Review overdue proposal')).not.toBeInTheDocument()
  })

  it('shows client contact info, copies contact value, and saves discussion notes', async () => {
    await renderLoaded()
    updateTask.mockResolvedValue({
      ...followUps[0],
      description: 'Discussed next steps.',
      version: 2,
    })

    fireEvent.click(screen.getAllByRole('button', { name: 'Contact info for Alice Smith' })[0])
    const dialog = screen.getByRole('dialog', { name: 'Client contact & discussion notes' })
    expect(dialog).toHaveTextContent('alice@example.com')
    expect(screen.getByLabelText('Subject')).toHaveValue('Follow-up: Review overdue proposal')

    fireEvent.click(screen.getByRole('button', { name: 'Phone' }))
    expect(screen.getByText('416-555-0101')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Email' }))
    const writeText = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(navigator, 'clipboard', {
      configurable: true,
      value: { writeText },
    })

    fireEvent.click(screen.getByRole('button', { name: 'Copy' }))
    await waitFor(() => expect(writeText).toHaveBeenCalledWith('alice@example.com'))

    fireEvent.change(screen.getByLabelText('Discussion notes'), {
      target: { value: 'Discussed next steps.' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Save discussion' }))

    await waitFor(() =>
      expect(updateTask).toHaveBeenCalledWith(FOLLOW_UP_1, {
        description: 'Discussed next steps.',
        expected_version: 1,
      }),
    )
    expect(dialog).toHaveTextContent('Discussion notes saved.')
    await waitFor(
      () =>
        expect(
          screen.queryByRole('dialog', { name: 'Client contact & discussion notes' }),
        ).not.toBeInTheDocument(),
      { timeout: 2000 },
    )
  })

  it.each([
    ['Overdue', 'Review overdue proposal', 'Send meeting summary'],
    ['Due Today', 'Send meeting summary', 'Review overdue proposal'],
    ['Upcoming', 'Prepare insurance options', 'Send meeting summary'],
  ])('filters records by %s', async (filter, visible, hidden) => {
    await renderLoaded()
    fireEvent.click(screen.getByRole('button', { name: filter }))
    expect(screen.getByText(visible)).toBeInTheDocument()
    expect(screen.queryByText(hidden)).not.toBeInTheDocument()
  })

  it('excludes cancelled follow-ups from overdue and upcoming filters and counts', async () => {
    const cancelledFollowUps = [
      { ...followUps[0], id: 'f-4', title: 'Cancelled overdue', task_status: 'cancelled' },
      { ...followUps[2], id: 'f-5', title: 'Cancelled upcoming', task_status: 'cancelled' },
    ]
    listTasks.mockResolvedValue(cancelledFollowUps)
    listClients.mockResolvedValue(clients)

    render(<FollowUps />)
    await screen.findByText('Cancelled overdue')

    const summary = screen.getByRole('region', { name: 'Follow-up summary' })
    expect(within(summary).getByText('Overdue outreach').parentElement).toHaveTextContent('0')
    expect(within(summary).getByText('Upcoming').parentElement).toHaveTextContent('0')

    fireEvent.click(screen.getByRole('button', { name: 'Overdue' }))
    expect(screen.getByText('No follow-ups match your filters.')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Upcoming' }))
    expect(screen.getByText('No follow-ups match your filters.')).toBeInTheDocument()
  })

  it('shows empty and loading error states', async () => {
    listTasks.mockResolvedValueOnce([])
    listClients.mockResolvedValueOnce(clients)
    const { unmount } = render(<FollowUps />)
    expect(await screen.findByText('No follow-ups match your filters.')).toBeInTheDocument()
    unmount()

    listTasks.mockRejectedValueOnce(new Error('Unable to load follow-ups.'))
    listClients.mockResolvedValueOnce(clients)
    render(<FollowUps />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Unable to load follow-ups.')
  })

  it('creates a follow-up with v2 task payload', async () => {
    await renderLoaded([])
    createTask.mockResolvedValue({ id: 'f-new' })
    listTasks.mockResolvedValue([followUps[0]])

    fireEvent.click(screen.getByRole('button', { name: 'New Follow-Up' }))
    fireEvent.change(screen.getByLabelText('Client'), { target: { value: CLIENT_2 } })
    fireEvent.change(screen.getByLabelText('Reason'), { target: { value: 'Call client' } })
    fireEvent.change(screen.getByLabelText('Planning stage'), {
      target: { value: 'financial_plan' },
    })
    fireEvent.change(screen.getByLabelText('Due date'), { target: { value: today } })
    fireEvent.click(screen.getByRole('button', { name: 'Create follow-up' }))

    await waitFor(() =>
      expect(createTask).toHaveBeenCalledWith({
        title: 'Call client',
        task_type: 'follow_up',
        category: 'follow_ups',
        client_id: CLIENT_2,
        onboarding_stage: 'financial_plan',
        due_at: dateInputToAwareIso(today),
        priority: 'medium',
        task_status: 'todo',
      }),
    )
  })

  it('edits an existing follow-up and saves the changed title', async () => {
    await renderLoaded()
    updateTask.mockResolvedValue({ ...followUps[0], title: 'Updated reason', version: 2 })

    fireEvent.click(screen.getAllByRole('button', { name: 'Edit' })[0])
    fireEvent.change(screen.getByLabelText('Reason'), { target: { value: 'Updated reason' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save changes' }))

    await waitFor(() =>
      expect(updateTask).toHaveBeenCalledWith(FOLLOW_UP_1, {
        title: 'Updated reason',
        onboarding_stage: 'financial_plan',
        due_at: dateInputToAwareIso(addDays(-1)),
        priority: 'high',
        task_status: 'todo',
        expected_version: 1,
      }),
    )
  })

  it('updates status, priority, stage, and due date inline with expected_version', async () => {
    await renderLoaded()
    updateTask
      .mockResolvedValueOnce({ ...followUps[0], task_status: 'completed', version: 2 })
      .mockResolvedValueOnce({
        ...followUps[0],
        task_status: 'completed',
        priority: 'low',
        version: 3,
      })
      .mockResolvedValueOnce({
        ...followUps[0],
        task_status: 'completed',
        priority: 'low',
        onboarding_stage: 'tax_education',
        version: 4,
      })
      .mockResolvedValueOnce({
        ...followUps[0],
        task_status: 'completed',
        priority: 'low',
        onboarding_stage: 'tax_education',
        due_at: dateInputToAwareIso(addDays(2)),
        version: 5,
      })

    fireEvent.change(screen.getAllByRole('combobox', { name: 'Status for Alice Smith' })[0], {
      target: { value: 'completed' },
    })
    await waitFor(() =>
      expect(updateTask).toHaveBeenCalledWith(FOLLOW_UP_1, {
        task_status: 'completed',
        expected_version: 1,
      }),
    )

    fireEvent.change(screen.getAllByRole('combobox', { name: 'Priority for Alice Smith' })[0], {
      target: { value: 'low' },
    })
    await waitFor(() =>
      expect(updateTask).toHaveBeenCalledWith(FOLLOW_UP_1, {
        priority: 'low',
        expected_version: 2,
      }),
    )

    fireEvent.change(
      screen.getAllByRole('combobox', { name: 'Planning stage for Alice Smith' })[0],
      { target: { value: 'tax_education' } },
    )
    await waitFor(() =>
      expect(updateTask).toHaveBeenCalledWith(FOLLOW_UP_1, {
        onboarding_stage: 'tax_education',
        expected_version: 3,
      }),
    )

    fireEvent.change(screen.getAllByLabelText('Due date for Alice Smith')[0], {
      target: { value: addDays(2) },
    })
    await waitFor(() =>
      expect(updateTask).toHaveBeenCalledWith(FOLLOW_UP_1, {
        due_at: dateInputToAwareIso(addDays(2)),
        expected_version: 4,
      }),
    )
  })

  it('displays an error when discussion notes cannot be saved', async () => {
    await renderLoaded()
    fireEvent.click(screen.getAllByRole('button', { name: 'Contact info for Alice Smith' })[0])
    fireEvent.change(screen.getByLabelText('Discussion notes'), {
      target: { value: 'Notes that fail to save.' },
    })
    updateTask.mockRejectedValueOnce(new Error('Unable to save discussion notes.'))
    fireEvent.click(screen.getByRole('button', { name: 'Save discussion' }))

    expect(
      await screen.findByText('Unable to save discussion notes. Please retry.'),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('dialog', { name: 'Client contact & discussion notes' }),
    ).toBeInTheDocument()
  })

  it('displays save errors for create and prevents blank required submissions', async () => {
    await renderLoaded([])
    fireEvent.click(screen.getByRole('button', { name: 'New Follow-Up' }))
    fireEvent.click(screen.getByRole('button', { name: 'Create follow-up' }))
    expect(createTask).not.toHaveBeenCalled()

    fireEvent.change(screen.getByLabelText('Client'), { target: { value: CLIENT_1 } })
    fireEvent.change(screen.getByLabelText('Reason'), { target: { value: 'Call client' } })
    fireEvent.change(screen.getByLabelText('Planning stage'), {
      target: { value: 'financial_plan' },
    })
    fireEvent.change(screen.getByLabelText('Due date'), { target: { value: today } })

    createTask.mockRejectedValueOnce(new Error('Unable to create follow-up.'))
    fireEvent.click(screen.getByRole('button', { name: 'Create follow-up' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Unable to create follow-up.')
  })
})

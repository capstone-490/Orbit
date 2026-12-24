// @vitest-environment jsdom

import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import { listMeetings } from '../api/meetings'
import { createTask, listTasks, updateTask } from '../api/tasks'
import ClientTasks from '../components/client_profile/ClientTasks'

vi.mock('../api/tasks', () => ({
  createTask: vi.fn(),
  deleteTask: vi.fn(),
  listTasks: vi.fn(),
  updateTask: vi.fn(),
}))
vi.mock('../api/meetings', () => ({
  listMeetings: vi.fn(),
}))

const clientId = 'c213c3d4-8c77-4cc1-8c7c-8d85c8c0f1df'
const meetingId = 'd213c3d4-8c77-4cc1-8c7c-8d85c8c0f1df'
const meeting = {
  id: meetingId,
  title: 'FC1 Meeting',
  completion_status: 'scheduled',
  scheduled_at: '2030-01-15T15:00:00Z',
}
const tasks = [
  {
    id: 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa',
    title: 'Review portfolio',
    task_type: 'general',
    category: 'presentations',
    priority: 'high',
    due_at: '2026-12-10T12:00:00Z',
    task_status: 'todo',
    version: 1,
  },
  {
    id: 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb',
    title: 'Discuss next steps',
    task_type: 'follow_up',
    category: 'follow_ups',
    priority: 'medium',
    due_at: '2026-12-12T12:00:00Z',
    task_status: 'in_progress',
    version: 1,
  },
  {
    id: 'cccccccc-cccc-4ccc-8ccc-cccccccccccc',
    title: 'Prepare FC2 deck',
    task_type: 'general',
    category: 'presentations',
    priority: 'low',
    due_at: null,
    task_status: 'completed',
    version: 2,
  },
]

beforeEach(() => {
  vi.clearAllMocks()
  listTasks.mockResolvedValue(tasks)
  listMeetings.mockResolvedValue([])
})

afterEach(() => {
  cleanup()
})

describe('ClientTasks', () => {
  it('filters client tasks, reports active count, and links email to the client', async () => {
    render(
      <ClientTasks
        client={{
          id: clientId,
          display_name: 'Alice Smith',
          email: 'alice@example.com',
          onboarding_stage: 'investment_education',
        }}
        clientId={clientId}
      />,
    )

    expect(await screen.findByText('Review portfolio')).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent('2 active tasks')
    expect(screen.getByRole('link', { name: 'Send Email' })).toHaveAttribute(
      'href',
      'mailto:alice@example.com',
    )

    fireEvent.click(screen.getByRole('button', { name: 'Follow-ups' }))
    const list = screen.getByRole('list')
    expect(within(list).getByText('Discuss next steps')).toBeInTheDocument()
    expect(within(list).queryByText('Review portfolio')).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Completed' }))
    expect(within(screen.getByRole('list')).getByText('Prepare FC2 deck')).toBeInTheDocument()
  })

  it('does not expose a mail link when the client has no email', async () => {
    render(
      <ClientTasks
        client={{ id: clientId, display_name: 'Alice Smith', email: null }}
        clientId={clientId}
      />,
    )

    await screen.findByText('Review portfolio')
    expect(screen.queryByRole('link', { name: 'Send Email' })).not.toBeInTheDocument()
  })

  it('creates a task linked to a client meeting', async () => {
    listMeetings.mockResolvedValue([meeting])
    createTask.mockResolvedValue({
      id: 'dddddddd-dddd-4ddd-8ddd-dddddddddddd',
      title: 'Account agreement signed',
      task_type: 'general',
      category: 'presentations',
      priority: 'medium',
      due_at: null,
      task_status: 'todo',
      meeting_id: meetingId,
      version: 1,
    })
    render(
      <ClientTasks
        client={{ id: clientId, display_name: 'Alice Smith', onboarding_stage: '' }}
        clientId={clientId}
      />,
    )

    await screen.findByText('Review portfolio')
    fireEvent.change(screen.getByLabelText(/Title/i), {
      target: { value: 'Account agreement signed' },
    })
    fireEvent.change(screen.getByLabelText(/Meeting \(Optional\)/i), {
      target: { value: meetingId },
    })
    fireEvent.click(screen.getByRole('button', { name: '+ Add Task' }))

    await waitFor(() =>
      expect(createTask).toHaveBeenCalledWith(
        expect.objectContaining({
          title: 'Account agreement signed',
          client_id: clientId,
          meeting_id: meetingId,
        }),
      ),
    )
  })

  it('changes a task meeting and shows the meeting label', async () => {
    listMeetings.mockResolvedValue([meeting])
    listTasks.mockResolvedValue([
      {
        ...tasks[0],
        meeting_id: null,
      },
      {
        ...tasks[1],
        meeting_id: meetingId,
      },
    ])
    updateTask.mockResolvedValue({
      ...tasks[0],
      meeting_id: meetingId,
      version: 2,
    })
    render(
      <ClientTasks
        client={{ id: clientId, display_name: 'Alice Smith', onboarding_stage: '' }}
        clientId={clientId}
      />,
    )

    expect(await screen.findByText('Meeting: FC1 Meeting')).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Meeting for Review portfolio'), {
      target: { value: meetingId },
    })

    await waitFor(() =>
      expect(updateTask).toHaveBeenCalledWith(
        tasks[0].id,
        expect.objectContaining({ meeting_id: meetingId }),
      ),
    )
  })

  it('reports a meeting-loading error', async () => {
    listMeetings.mockRejectedValue(new Error('Unable to load meetings'))
    render(
      <ClientTasks
        client={{ id: clientId, display_name: 'Alice Smith', onboarding_stage: '' }}
        clientId={clientId}
      />,
    )

    expect(await screen.findByRole('alert')).toHaveTextContent('Unable to load meetings')
  })
})

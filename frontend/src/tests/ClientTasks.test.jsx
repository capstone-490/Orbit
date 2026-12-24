// @vitest-environment jsdom

import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import { listMeetings } from '../api/meetings'
import { listTasks } from '../api/tasks'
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
})

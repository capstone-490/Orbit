import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { useState } from 'react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, test, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import { updateTask } from '../../api/tasks'
import DashboardTasks from '../../components/dashboard/DashboardTasks'

vi.mock('../../api/tasks', () => ({
  updateTask: vi.fn(),
}))

const renderDashboardTasks = (props) =>
  render(
    <MemoryRouter>
      <DashboardTasks {...props} />
    </MemoryRouter>,
  )

function StatefulDashboardTasks({ tasks }) {
  const [currentTasks, setCurrentTasks] = useState(tasks)
  const handleTaskUpdated = (updatedTask) => {
    setCurrentTasks((current) =>
      current.map((task) => (task.id === updatedTask.id ? { ...task, ...updatedTask } : task)),
    )
  }
  return <DashboardTasks priorityTasks={currentTasks} onTaskUpdated={handleTaskUpdated} />
}

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  vi.clearAllMocks()
})

describe('DashboardTasks Component', () => {
  const mockTasks = [
    {
      id: 'task-1',
      title: 'Follow up after Corporate Introduction',
      client_display_name: 'Sarah Smith',
      due_at: '2026-10-16T16:00:00Z',
      task_status: 'todo',
      version: 1,
    },
    {
      id: 'task-2',
      title: 'Schedule Insurance Education (FC3)',
      client_display_name: 'Elena Rostova',
      due_at: '2026-10-17T16:00:00Z',
      task_status: 'todo',
      version: 1,
    },
    {
      id: 'task-3',
      title: 'Prepare personalized financial plan',
      client_display_name: 'Marcus Sterling',
      due_at: '2026-10-20T16:00:00Z',
      task_status: 'todo',
      version: 1,
    },
    {
      id: 'task-4',
      title: 'Extra Task Beyond Limit',
      client_display_name: 'David Vance',
      due_at: '2026-10-30T16:00:00Z',
      task_status: 'todo',
      version: 1,
    },
  ]

  test('renders tasks limited by slice constraint and displays titles, clients, and formatted dates', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-10-16T12:00:00'))
    renderDashboardTasks({ priorityTasks: mockTasks })

    expect(screen.getByText('Follow up after Corporate Introduction')).toBeInTheDocument()
    expect(screen.getByText('Sarah Smith')).toBeInTheDocument()
    expect(screen.getByText('TODAY')).toBeInTheDocument()
    expect(screen.getByText('Schedule Insurance Education (FC3)')).toBeInTheDocument()
    expect(screen.getByText('TOMORROW')).toBeInTheDocument()
    expect(screen.getByText('Prepare personalized financial plan')).toBeInTheDocument()
    expect(screen.getByText('OCT 20')).toBeInTheDocument()
    expect(screen.queryByText('Extra Task Beyond Limit')).not.toBeInTheDocument()
  })

  test('shows a message when a task has no assigned client', () => {
    renderDashboardTasks({ priorityTasks: [{ ...mockTasks[0], client_display_name: null }] })
    expect(screen.getByText('No client assigned')).toBeInTheDocument()
  })

  test('displays the task workflow status', () => {
    renderDashboardTasks({
      priorityTasks: [
        { ...mockTasks[0], task_status: 'todo' },
        { ...mockTasks[1], task_status: 'in_progress' },
        { ...mockTasks[2], task_status: 'in_review' },
      ],
    })
    expect(screen.getByText('To Do')).toBeInTheDocument()
    expect(screen.getByText('In Progress')).toBeInTheDocument()
    expect(screen.getByText('In Review')).toBeInTheDocument()
  })

  test('flags past due incomplete tasks as overdue', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-10-16T12:00:00'))
    renderDashboardTasks({
      priorityTasks: [
        { ...mockTasks[0], due_at: '2026-10-15T16:00:00Z' },
        { ...mockTasks[1], due_at: '2026-10-17T16:00:00Z' },
      ],
    })
    expect(screen.getByText('OVERDUE · OCT 15')).toBeInTheDocument()
    expect(document.querySelector('.task-item.overdue')).toBeInTheDocument()
    expect(document.querySelectorAll('.task-item.overdue')).toHaveLength(1)
  })

  test('does not display completed past due tasks', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-10-16T12:00:00'))
    renderDashboardTasks({
      priorityTasks: [
        { ...mockTasks[0], due_at: '2026-10-15T16:00:00Z', task_status: 'completed' },
      ],
    })
    expect(screen.queryByText(mockTasks[0].title)).not.toBeInTheDocument()
    expect(document.querySelector('.task-item.overdue')).not.toBeInTheDocument()
  })

  test('updates task completion through the v2 API with expected_version and notifies the parent', async () => {
    const updatedTask = { ...mockTasks[0], task_status: 'completed', version: 2 }
    updateTask.mockResolvedValue(updatedTask)

    render(
      <MemoryRouter>
        <StatefulDashboardTasks tasks={mockTasks} />
      </MemoryRouter>,
    )

    fireEvent.click(screen.getAllByRole('checkbox')[0])

    await waitFor(() => {
      expect(updateTask).toHaveBeenCalledWith('task-1', {
        task_status: 'completed',
        expected_version: 1,
      })
      expect(screen.queryByText(mockTasks[0].title)).not.toBeInTheDocument()
      expect(screen.getByText(mockTasks[3].title)).toBeInTheDocument()
    })
  })

  test('shows an error and re-enables the checkbox if the update fails', async () => {
    updateTask.mockRejectedValue(new Error('Could not update task. Please try again.'))
    renderDashboardTasks({ priorityTasks: mockTasks })

    const checkbox = screen.getAllByRole('checkbox')[0]
    fireEvent.click(checkbox)

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Could not update task. Please try again.',
    )
    expect(checkbox).toBeEnabled()
  })

  test('links to the Tasks page', () => {
    renderDashboardTasks({ priorityTasks: mockTasks })
    expect(screen.getByRole('link', { name: 'View All (4) Tasks' })).toHaveAttribute(
      'href',
      '/tasks',
    )
  })
})

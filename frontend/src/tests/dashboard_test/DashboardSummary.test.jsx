import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, test, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import DashboardSummary from '../../components/dashboard/DashboardSummary'

afterEach(() => {
  cleanup()
  vi.useRealTimers()
})

describe('DashboardSummary Component', () => {
  test('renders all card titles and zero defaults when empty', () => {
    render(<DashboardSummary />)
    expect(screen.getByText('TOTAL CLIENTS')).toBeInTheDocument()
    expect(screen.getByText('UPCOMING MEETINGS')).toBeInTheDocument()
    expect(screen.getByText('PENDING TASKS')).toBeInTheDocument()
    expect(screen.getAllByRole('article')).toHaveLength(3)
    expect(screen.getAllByText('0')).toHaveLength(3)
  })

  test('renders primary metric values from live clients, schedule, and tasks', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-10-30T12:00:00'))
    render(
      <DashboardSummary
        clients={[{ created_at: '2026-10-05T10:00:00Z' }, { created_at: '2026-09-01T10:00:00Z' }]}
        schedule={[{ time: '2026-10-30T16:00:00', completionStatus: 'scheduled' }]}
        tasks={[
          { task_status: 'todo', due_at: '2026-10-31T12:00:00Z' },
          { task_status: 'in_progress', due_at: '2026-11-01T12:00:00Z' },
          { task_status: 'in_review', due_at: '2026-11-02T12:00:00Z' },
        ]}
      />,
    )
    expect(screen.getByText('2')).toBeInTheDocument()
    expect(screen.getByText('1')).toBeInTheDocument()
    expect(screen.getByText('3')).toBeInTheDocument()
  })

  test('excludes completed and cancelled tasks from the pending task count', () => {
    render(
      <DashboardSummary
        tasks={[
          { task_status: 'todo' },
          { task_status: 'completed' },
          { task_status: 'cancelled' },
          { task_status: 'in_review' },
        ]}
      />,
    )
    expect(screen.getByText('2')).toBeInTheDocument()
  })

  test('excludes overdue, completed, and cancelled meetings from the upcoming meeting count', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-10-30T12:00:00'))
    render(
      <DashboardSummary
        schedule={[
          { time: '2026-10-30T11:00:00', completionStatus: 'scheduled' },
          { time: '2026-10-30T16:00:00', completionStatus: 'scheduled' },
          { time: '2026-10-30T13:00:00', completionStatus: 'scheduled' },
          { time: '2026-10-30T14:00:00', completionStatus: 'completed' },
          { time: '2026-10-30T15:00:00', completionStatus: 'cancelled' },
        ]}
      />,
    )
    expect(screen.getByText('2')).toBeInTheDocument()
    expect(screen.getByText(/Next:/)).toHaveTextContent('Next: 10/30/2026, 1:00:00 PM')
  })

  test('counts tasks overdue by date without marking tasks due today overdue', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-10-29T13:15:00'))
    render(
      <DashboardSummary
        tasks={[
          { due_at: '2026-10-28T16:00:00Z', task_status: 'todo' },
          { due_at: '2026-10-29T16:00:00Z', task_status: 'in_progress' },
          { due_at: '2026-10-27T16:00:00Z', task_status: 'completed' },
          { due_at: 'invalid', task_status: 'in_review' },
        ]}
      />,
    )
    expect(screen.getByText('1 overdue')).toBeInTheDocument()
  })

  test('excludes completed overdue tasks from the overdue count', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-10-29T13:15:00'))
    render(
      <DashboardSummary
        tasks={[
          { due_at: '2026-10-28T16:00:00Z', task_status: 'completed' },
          { due_at: '2026-10-27T16:00:00Z', task_status: 'completed' },
        ]}
      />,
    )
    expect(screen.getByText('0 overdue')).toBeInTheDocument()
  })

  test('counts clients created during the current month', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-10-29T12:00:00'))
    render(
      <DashboardSummary
        clients={[
          { created_at: '2026-10-01T15:00:00Z' },
          { created_at: '2026-10-28T17:57:27.425682+00:00' },
          { created_at: '2026-09-29T23:59:59Z' },
          { created_at: 'not-a-date' },
          {},
        ]}
      />,
    )
    expect(screen.getByText('+2 this month')).toBeInTheDocument()
  })

  test('counts all three clients with current-month API timestamps', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-10-29T12:00:00'))
    render(
      <DashboardSummary
        clients={[
          { created_at: '2026-10-28T17:57:27.425682+00:00' },
          { created_at: '2026-10-28T17:57:27.425682+00:00' },
          { created_at: '2026-10-28T17:57:27.425682+00:00' },
        ]}
      />,
    )
    expect(screen.getByText('+3 this month')).toBeInTheDocument()
  })
})

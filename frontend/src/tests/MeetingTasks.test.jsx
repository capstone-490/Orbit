// @vitest-environment jsdom

import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import { updateTask } from '../api/tasks'
import MeetingTasks from '../components/MeetingTasks'

vi.mock('../api/tasks', () => ({
  updateTask: vi.fn(),
}))

beforeEach(() => vi.clearAllMocks())
afterEach(() => cleanup())

describe('MeetingTasks', () => {
  it('shows an expandable task count and marks a task done', async () => {
    updateTask.mockResolvedValue({
      id: 'task-1',
      task_status: 'completed',
      version: 2,
    })
    render(
      <MeetingTasks
        tasks={[
          {
            id: 'task-1',
            title: 'Account agreement signed',
            task_status: 'todo',
            version: 1,
          },
          {
            id: 'task-2',
            title: 'Beneficiary form collected',
            task_status: 'todo',
            version: 1,
          },
        ]}
      />,
    )

    expect(screen.getByText('2 tasks for this meeting')).toBeInTheDocument()
    fireEvent.click(screen.getByText('2 tasks for this meeting'))
    const checkbox = screen.getByRole('checkbox', { name: 'Complete Account agreement signed' })
    expect(checkbox).not.toBeChecked()
    fireEvent.click(checkbox)

    await waitFor(() =>
      expect(updateTask).toHaveBeenCalledWith('task-1', {
        task_status: 'completed',
        expected_version: 1,
      }),
    )
    expect(await screen.findByText('Account agreement signed')).toHaveClass('is-completed')
    expect(checkbox).toBeChecked()
    expect(checkbox).toBeDisabled()
    expect(
      screen.getByRole('checkbox', { name: 'Complete Beneficiary form collected' }),
    ).not.toBeChecked()
  })

  it('disables the checkbox while completing a task', async () => {
    let resolveUpdate
    updateTask.mockReturnValue(
      new Promise((resolve) => {
        resolveUpdate = resolve
      }),
    )
    render(
      <MeetingTasks
        tasks={[{ id: 'task-1', title: 'Prepare materials', task_status: 'todo', version: 1 }]}
      />,
    )

    fireEvent.click(screen.getByText('1 task for this meeting'))
    const checkbox = screen.getByRole('checkbox', { name: 'Complete Prepare materials' })
    fireEvent.click(checkbox)
    expect(checkbox).toBeDisabled()

    resolveUpdate({ id: 'task-1', task_status: 'completed', version: 2 })
    await waitFor(() => expect(checkbox).toBeChecked())
  })

  it('shows an error when a task cannot be marked done', async () => {
    updateTask.mockRejectedValue(new Error('Unable to update task'))
    render(
      <MeetingTasks
        tasks={[
          {
            id: 'task-1',
            title: 'Account agreement signed',
            task_status: 'todo',
            version: 1,
          },
        ]}
      />,
    )

    fireEvent.click(screen.getByText('1 task for this meeting'))
    const checkbox = screen.getByRole('checkbox', { name: 'Complete Account agreement signed' })
    fireEvent.click(checkbox)

    expect(await screen.findByRole('alert')).toHaveTextContent('Unable to update task')
    expect(checkbox).not.toBeChecked()
    expect(checkbox).toBeEnabled()
  })
})

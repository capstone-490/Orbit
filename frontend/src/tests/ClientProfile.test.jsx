// @vitest-environment jsdom

import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import ClientProfile from '../pages/ClientProfile'

vi.mock('../services/AuthApi', () => ({
  API_BASE_URL: '/api/v1',
  getCurrentAdvisor: vi.fn().mockResolvedValue({ id: 2 }),
  withAuthCredentials: (options = {}) => ({ ...options, credentials: 'include' }),
}))

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.clearAllMocks()
})

const client = {
  id: 10,
  name: 'Sarah Smith',
  email: 'sarah@example.com',
  phone_number: '416-555-0101',
}
const task = {
  id: 1,
  taskTitle: 'Prepare portfolio presentation',
  dueDate: '2026-12-01',
  status: 'TO_DO',
  category: 'Presentations',
  priority: 'High',
}
const followUp = {
  id: 3,
  client_id: 10,
  reason: 'Discuss investment options',
  due_date: '2026-12-04',
  status: 'Pending',
  priority: 'Medium',
}

function response(data, ok = true) {
  return { ok, json: vi.fn().mockResolvedValue(data) }
}

function mockProfileFetch(overrides = {}) {
  vi.stubGlobal(
    'fetch',
    vi.fn((url, options = {}) => {
      if (options.method === 'POST') {
        return Promise.resolve(
          response({
            id: 9,
            taskTitle: 'Send summary',
            dueDate: '2026-12-10',
            status: 'TO_DO',
            category: 'Follow-ups',
            priority: 'Low',
            clientId: 10,
          }),
        )
      }
      if (options.method === 'PATCH') {
        return Promise.resolve(response({ id: 1, status: 'COMPLETED' }))
      }
      if (url === '/api/v1/clients/10') return Promise.resolve(response(client))
      if (url.includes('/tasks?')) return Promise.resolve(response([task]))
      if (url.includes('/follow-ups')) return Promise.resolve(response([followUp]))
      return Promise.resolve(response([], false))
    }),
  )
  Object.assign(globalThis.fetch, overrides)
}

function renderProfile() {
  return render(
    <MemoryRouter initialEntries={['/clients/10']}>
      <Routes>
        <Route path="/clients/:clientId" element={<ClientProfile />} />
      </Routes>
    </MemoryRouter>,
  )
}

describe('ClientProfile', () => {
  it('shows this client’s tasks and follow-ups with priority, status, and due date', async () => {
    mockProfileFetch()
    renderProfile()

    expect(await screen.findByText('Prepare portfolio presentation')).toBeInTheDocument()
    expect(screen.getByText('Discuss investment options')).toBeInTheDocument()
    expect(screen.getByText('High')).toBeInTheDocument()
    expect(screen.getByText('To do')).toBeInTheDocument()
    expect(screen.getByText(/Dec 1, 2026/)).toBeInTheDocument()
    expect(screen.getByText('2 Active Tasks')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Send Email' })).toHaveAttribute(
      'href',
      'mailto:sarah@example.com',
    )
    expect(fetch).toHaveBeenCalledWith(
      '/api/v1/advisors/2/tasks?client_id=10',
      expect.objectContaining({ credentials: 'include' }),
    )
    expect(fetch).toHaveBeenCalledWith(
      '/api/v1/follow-ups?client_id=10',
      expect.objectContaining({ credentials: 'include' }),
    )
  })

  it('filters categories and completes a task', async () => {
    mockProfileFetch()
    renderProfile()

    await screen.findByText('Prepare portfolio presentation')
    fireEvent.click(screen.getByRole('button', { name: 'Follow-ups' }))
    expect(screen.getByText('Discuss investment options')).toBeInTheDocument()
    expect(screen.queryByText('Prepare portfolio presentation')).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Presentations' }))
    const presentationTask = screen.getByText('Prepare portfolio presentation')
    expect(presentationTask).toBeInTheDocument()
    fireEvent.click(
      within(presentationTask.closest('li')).getByRole('button', { name: 'Complete' }),
    )

    await waitFor(() => {
      expect(fetch).toHaveBeenCalledWith(
        '/api/v1/advisors/tasks/1',
        expect.objectContaining({
          method: 'PATCH',
          body: JSON.stringify({ status: 'COMPLETED' }),
        }),
      )
    })
    fireEvent.click(screen.getByRole('button', { name: 'Completed' }))
    expect(screen.getByText('Prepare portfolio presentation')).toBeInTheDocument()
    expect(screen.getAllByText('Completed')).toHaveLength(2)
  })

  it('adds a task with its client prefilled and opens email addressed to the client', async () => {
    mockProfileFetch()
    renderProfile()

    await screen.findByText('Prepare portfolio presentation')
    fireEvent.click(screen.getByRole('button', { name: '+ Add Task' }))
    const dialog = screen.getByRole('dialog', { name: 'Add Task for Sarah Smith' })
    fireEvent.change(within(dialog).getByLabelText('Task title'), {
      target: { value: 'Send summary' },
    })
    fireEvent.change(within(dialog).getByLabelText('Category'), {
      target: { value: 'Follow-ups' },
    })
    fireEvent.change(within(dialog).getByLabelText('Priority'), {
      target: { value: 'Low' },
    })
    fireEvent.change(within(dialog).getByLabelText('Due date'), {
      target: { value: '2026-12-10' },
    })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Add Task' }))

    expect(await screen.findByText('Send summary')).toBeInTheDocument()
    expect(fetch).toHaveBeenCalledWith(
      '/api/v1/advisors/2/tasks',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({
          taskTitle: 'Send summary',
          dueDate: '2026-12-10',
          category: 'Follow-ups',
          priority: 'Low',
          clientId: 10,
        }),
      }),
    )
    expect(screen.getByRole('link', { name: 'Send Email' })).toHaveAttribute(
      'href',
      'mailto:sarah@example.com',
    )
  })
})

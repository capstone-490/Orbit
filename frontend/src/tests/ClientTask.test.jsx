// @vitest-environment jsdom

import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import { Link, MemoryRouter, Route, Routes } from 'react-router-dom'
import ClientInfo from '../pages/ClientInfo'
import { getCurrentAdvisor } from '../services/AuthApi'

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

beforeEach(() => {
  vi.mocked(getCurrentAdvisor).mockResolvedValue({ id: 2 })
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

function deferred() {
  let resolve
  const promise = new Promise((resolvePromise) => {
    resolve = resolvePromise
  })
  return { promise, resolve }
}

function mockProfileFetch({
  clientResponse = response(client),
  taskResponse = response([task]),
  followUpResponse = response([followUp]),
  createResponse = response({
    id: 9,
    taskTitle: 'Send summary',
    dueDate: '2026-12-10',
    status: 'TO_DO',
    category: 'Follow-ups',
    priority: 'Low',
    clientId: 10,
  }),
  patchResponse = response({ id: 1, status: 'COMPLETED' }),
} = {}) {
  const fetchMock = vi.fn((url, options = {}) => {
    if (options.method === 'POST') return Promise.resolve(createResponse)
    if (options.method === 'PATCH') return Promise.resolve(patchResponse)
    if (url === '/api/v1/clients/10') return Promise.resolve(clientResponse)
    if (url.includes('/tasks?')) return Promise.resolve(taskResponse)
    if (url.includes('/follow-ups')) return Promise.resolve(followUpResponse)
    return Promise.resolve(response([], false))
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

async function renderClientTasks() {
  render(
    <MemoryRouter initialEntries={['/clients/10']}>
      <Routes>
        <Route path="/clients/:clientId" element={<ClientInfo />} />
      </Routes>
    </MemoryRouter>,
  )
  await screen.findByRole('heading', { name: 'Sarah Smith' })
  fireEvent.click(screen.getByRole('tab', { name: 'Tasks' }))
}

describe('Client tasks tab', () => {
  it('shows this client’s tasks and follow-ups with priority, status, and due date', async () => {
    mockProfileFetch()
    await renderClientTasks()

    expect(await screen.findByText('Prepare portfolio presentation')).toBeInTheDocument()
    expect(screen.getByText('Discuss investment options')).toBeInTheDocument()
    expect(screen.getByText('High')).toBeInTheDocument()
    expect(screen.getByText('To do')).toBeInTheDocument()
    expect(screen.getByText(/Dec 1, 2026/)).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent('2 active tasks')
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

  it.each([null, undefined, ''])('hides Send Email when the client email is %s', async (email) => {
    mockProfileFetch({
      clientResponse: response({ ...client, email }),
      taskResponse: response([]),
      followUpResponse: response([]),
    })
    await renderClientTasks()

    expect(await screen.findByText('No tasks in this category.')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Send Email' })).not.toBeInTheDocument()
  })

  it('clears the previous client tasks and ignores responses after switching clients', async () => {
    const clientTwo = { ...client, id: 20, name: 'Jordan Doe' }
    const previousTasks = deferred()
    const previousFollowUps = deferred()
    const nextClient = deferred()
    const nextTasks = deferred()
    const nextFollowUps = deferred()

    const fetchMock = vi.fn((url) => {
      if (url === '/api/v1/clients/10') return Promise.resolve(response(client))
      if (url === '/api/v1/clients/20') return nextClient.promise
      if (url.includes('/tasks?client_id=10')) return previousTasks.promise
      if (url.includes('/follow-ups?client_id=10')) return previousFollowUps.promise
      if (url.includes('/tasks?client_id=20')) return nextTasks.promise
      if (url.includes('/follow-ups?client_id=20')) return nextFollowUps.promise
      return Promise.resolve(response([], false))
    })
    vi.stubGlobal('fetch', fetchMock)

    render(
      <MemoryRouter initialEntries={['/clients/10']}>
        <Link to="/clients/20">Open Jordan’s profile</Link>
        <Routes>
          <Route path="/clients/:clientId" element={<ClientInfo />} />
        </Routes>
      </MemoryRouter>,
    )
    await screen.findByRole('heading', { name: 'Sarah Smith' })
    fireEvent.click(screen.getByRole('tab', { name: 'Tasks' }))
    await screen.findByText('Loading client tasks...')

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        '/api/v1/advisors/2/tasks?client_id=10',
        expect.objectContaining({ signal: expect.any(AbortSignal) }),
      )
    })
    const previousTaskRequest = fetchMock.mock.calls.find(([url]) =>
      url.includes('/tasks?client_id=10'),
    )
    fireEvent.click(screen.getByRole('link', { name: 'Open Jordan’s profile' }))
    expect(await screen.findByRole('status')).toHaveTextContent('Loading client information')
    expect(screen.queryByRole('heading', { name: 'Sarah Smith' })).not.toBeInTheDocument()
    expect(previousTaskRequest[1].signal.aborted).toBe(true)
    nextClient.resolve(response(clientTwo))
    expect(await screen.findByRole('heading', { name: 'Jordan Doe' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('tab', { name: 'Tasks' }))
    await screen.findByText('Loading client tasks...')

    expect(screen.queryByText('Prepare portfolio presentation')).not.toBeInTheDocument()

    previousTasks.resolve(response([task]))
    previousFollowUps.resolve(response([followUp]))
    await Promise.resolve()
    expect(screen.queryByText('Prepare portfolio presentation')).not.toBeInTheDocument()

    nextTasks.resolve(response([{ ...task, id: 2, taskTitle: 'Review Jordan’s plan' }]))
    nextFollowUps.resolve(response([]))
    expect(await screen.findByText('Review Jordan’s plan')).toBeInTheDocument()
    expect(screen.queryByText('Prepare portfolio presentation')).not.toBeInTheDocument()
  })

  it('filters categories and completes a task', async () => {
    mockProfileFetch()
    await renderClientTasks()

    await screen.findByText('Prepare portfolio presentation')
    fireEvent.click(screen.getByRole('button', { name: 'Follow-ups' }))
    expect(screen.getByText('Discuss investment options')).toBeInTheDocument()
    expect(screen.queryByText('Prepare portfolio presentation')).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Presentations' }))
    const presentationTask = screen.getByText('Prepare portfolio presentation')
    expect(presentationTask).toBeInTheDocument()
    fireEvent.click(
      within(presentationTask.closest('li')).getByRole('button', {
        name: 'Complete Prepare portfolio presentation',
      }),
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
    await renderClientTasks()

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

  it.each([
    ['task', { taskResponse: response([], false) }, 'Unable to load this client’s tasks.'],
    [
      'follow-up',
      { followUpResponse: response([], false) },
      'Unable to load this client’s follow-ups.',
    ],
    ['task payload', { taskResponse: response({}) }, 'The client’s tasks could not be loaded.'],
  ])('shows a useful error when the %s request fails', async (_label, options, message) => {
    mockProfileFetch(options)
    await renderClientTasks()

    expect(await screen.findByRole('alert')).toHaveTextContent(message)
  })

  it('handles an invalid advisor response and a rejected profile load', async () => {
    vi.mocked(getCurrentAdvisor).mockResolvedValueOnce({ id: 0 })
    const fetchMock = mockProfileFetch()
    await renderClientTasks()

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Unable to identify the signed-in advisor.',
    )
    expect(fetchMock.mock.calls.some(([url]) => url.includes('/tasks?'))).toBe(false)

    cleanup()
    vi.mocked(getCurrentAdvisor).mockRejectedValueOnce(new Error('Session expired'))
    await renderClientTasks()
    expect(await screen.findByRole('alert')).toHaveTextContent('Session expired')
  })

  it('shows overview contact details and gracefully renders legacy task defaults', async () => {
    mockProfileFetch({
      taskResponse: response([
        { id: 5, taskTitle: 'Uncategorized task', status: 'Waiting', dueDate: null },
      ]),
      followUpResponse: response([]),
    })
    await renderClientTasks()
    await screen.findByText('Uncategorized task')

    expect(
      within(screen.getByText('Uncategorized task').closest('li')).getByText('Presentations'),
    ).toBeInTheDocument()
    expect(screen.getByText('Medium')).toBeInTheDocument()
    expect(screen.getByText('Waiting')).toBeInTheDocument()
    expect(screen.getByText('No due date')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('tab', { name: 'Overview' }))
    expect(screen.getByText('416-555-0101')).toBeInTheDocument()
    expect(screen.getByText('sarah@example.com')).toBeInTheDocument()
  })

  it('completes follow-ups and displays API errors for completion and task creation', async () => {
    const fetchMock = mockProfileFetch()
    await renderClientTasks()
    await screen.findByText('Discuss investment options')

    const followUpCard = screen.getByText('Discuss investment options').closest('li')
    fireEvent.click(
      within(followUpCard).getByRole('button', { name: 'Complete Discuss investment options' }),
    )
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        '/api/v1/follow-ups/3/status',
        expect.objectContaining({ body: JSON.stringify({ status: 'Completed' }) }),
      )
    })

    cleanup()
    mockProfileFetch({ patchResponse: response({}, false) })
    await renderClientTasks()
    await screen.findByText('Prepare portfolio presentation')
    fireEvent.click(
      within(screen.getByText('Prepare portfolio presentation').closest('li')).getByRole('button', {
        name: 'Complete Prepare portfolio presentation',
      }),
    )
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Unable to complete this task. Please try again.',
    )

    cleanup()
    mockProfileFetch({ createResponse: response({ detail: 'Task title is required.' }, false) })
    await renderClientTasks()
    await screen.findByText('Prepare portfolio presentation')
    fireEvent.click(screen.getByRole('button', { name: '+ Add Task' }))
    fireEvent.change(screen.getByLabelText('Task title'), { target: { value: 'New task' } })
    fireEvent.change(screen.getByLabelText('Due date'), { target: { value: '2026-12-10' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add Task' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Task title is required.')
    expect(screen.getByRole('dialog')).toBeInTheDocument()
  })
})

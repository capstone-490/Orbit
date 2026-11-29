// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import ClientInfo from '../pages/ClientInfo'
import { API_BASE_URL, getCurrentAdvisor } from '../services/AuthApi'

vi.mock('../services/AuthApi', () => ({
  API_BASE_URL: '/api/v1',
  getCurrentAdvisor: vi.fn().mockResolvedValue({ id: 2 }),
  withAuthCredentials: (options = {}) => ({ ...options, credentials: 'include' }),
}))

const client = {
  id: 1,
  name: 'Alice Smith',
  email: 'alice@example.com',
  phone_number: '514-555-1111',
  address: '100 Example Avenue',
  age: 42,
  occupation: 'Teacher',
  timeline: 'Financial Needs Analysis',
}

const response = (body, ok = true, status = 200) => ({
  ok,
  status,
  json: vi.fn().mockResolvedValue(body),
})

function renderClientInfo(path = '/clients/1') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/clients/:clientId" element={<ClientInfo />} />
      </Routes>
    </MemoryRouter>,
  )
}

beforeEach(() => {
  vi.mocked(getCurrentAdvisor).mockResolvedValue({ id: 2 })
  vi.stubGlobal(
    'fetch',
    vi.fn((url) => {
      if (url === '/api/v1/clients/1') return Promise.resolve(response(client))
      if (url.includes('/tasks?')) return Promise.resolve(response([]))
      if (url.includes('/follow-ups')) return Promise.resolve(response([]))
      return Promise.resolve(response([], false))
    }),
  )
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.clearAllMocks()
})

describe('Client information page', () => {
  it('loads the selected client profile', async () => {
    fetch.mockResolvedValueOnce(response(client))
    renderClientInfo('/clients/1')

    expect(await screen.findByRole('heading', { name: 'Alice Smith' })).toBeInTheDocument()
    expect(screen.getByText('alice@example.com')).toBeInTheDocument()
    expect(screen.getByText('514-555-1111')).toBeInTheDocument()
    expect(screen.getByText('100 Example Avenue')).toBeInTheDocument()
    expect(screen.getByText('42 years')).toBeInTheDocument()
    expect(screen.getByText('Teacher')).toBeInTheDocument()
    expect(screen.getByText('Financial Needs Analysis')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /back to clients/i })).toHaveAttribute(
      'href',
      '/clients',
    )
    expect(fetch).toHaveBeenCalledWith(`${API_BASE_URL}/clients/1`, { credentials: 'include' })
  })

  it('shows an explicit message when the client does not exist', async () => {
    fetch.mockResolvedValueOnce(response({ detail: 'Client not found' }, false, 404))
    renderClientInfo('/clients/999')

    expect(await screen.findByRole('alert')).toHaveTextContent('Client not found.')
    expect(screen.getByRole('link', { name: /back to clients/i })).toBeInTheDocument()
  })

  it('shows a general message when the client request fails', async () => {
    fetch.mockResolvedValueOnce(response({}, false, 500))
    renderClientInfo()

    expect(await screen.findByRole('alert')).toHaveTextContent('Unable to load client information.')
  })

  it('shows the request error when fetching the client rejects', async () => {
    fetch.mockRejectedValueOnce(new Error('Network unavailable'))
    renderClientInfo()

    expect(await screen.findByRole('alert')).toHaveTextContent('Network unavailable')
  })

  it('shows a fallback for optional fields', async () => {
    fetch.mockResolvedValueOnce(
      response({
        ...client,
        address: null,
        age: null,
        occupation: null,
        timeline: null,
      }),
    )
    renderClientInfo()

    expect(await screen.findByRole('heading', { name: 'Alice Smith' })).toBeInTheDocument()
    expect(screen.getAllByText('Not provided')).toHaveLength(4)
  })

  it('switches between client profile sections from the menu bar', async () => {
    fetch.mockResolvedValueOnce(response(client))
    renderClientInfo()

    await screen.findByRole('heading', { name: 'Alice Smith' })

    expect(screen.getByRole('tab', { name: 'Overview' })).toHaveAttribute('aria-selected', 'true')
    fireEvent.click(screen.getByRole('tab', { name: 'Timeline' }))

    expect(screen.getByRole('tab', { name: 'Timeline' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('tabpanel')).toHaveTextContent(
      'Planning stage: Financial Needs Analysis',
    )

    fireEvent.click(screen.getByRole('tab', { name: 'Documents' }))
    expect(screen.getByRole('tabpanel')).toHaveTextContent('Documents for this client')

    fireEvent.click(screen.getByRole('tab', { name: 'Tasks' }))
    expect(await screen.findByText('No tasks in this category.')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('tab', { name: 'Meetings' }))
    expect(screen.getByRole('tabpanel')).toHaveTextContent('Meetings for this client')
  })

  it('loads client-specific tasks within the existing client profile', async () => {
    vi.mocked(getCurrentAdvisor).mockResolvedValue({ id: 2 })
    fetch.mockImplementation((url) => {
      if (url === '/api/v1/clients/1') return Promise.resolve(response(client))
      if (url.includes('/tasks?client_id=1')) {
        return Promise.resolve(
          response([
            {
              id: 11,
              taskTitle: 'Review portfolio',
              status: 'IN_PROGRESS',
              dueDate: '2026-12-10',
              category: 'Presentations',
              priority: 'High',
            },
          ]),
        )
      }
      if (url === '/api/v1/follow-ups?client_id=1') {
        return Promise.resolve(
          response([
            {
              id: 12,
              reason: 'Discuss next steps',
              status: 'Pending',
              due_date: '2026-12-12',
              priority: 'Medium',
            },
          ]),
        )
      }
      return Promise.resolve(response([], false))
    })
    renderClientInfo()

    await screen.findByRole('heading', { name: 'Alice Smith' })
    const profileTabs = screen.getByRole('tablist', { name: 'Client profile sections' })
    const profileTabLabels = within(profileTabs)
      .getAllByRole('tab')
      .map((tab) => tab.textContent)
    expect(profileTabLabels).toEqual(
      expect.arrayContaining(['Overview', 'Timeline', 'Tasks', 'Meetings', 'Documents']),
    )
    fireEvent.click(screen.getByRole('tab', { name: 'Tasks' }))

    expect(await screen.findByText('Review portfolio')).toBeInTheDocument()
    expect(screen.getByText('Discuss next steps')).toBeInTheDocument()
    expect(screen.getByText('2 Active Tasks')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Send Email' })).toHaveAttribute(
      'href',
      'mailto:alice@example.com',
    )
    expect(fetch).toHaveBeenCalledWith(
      '/api/v1/advisors/2/tasks?client_id=1',
      expect.objectContaining({ credentials: 'include' }),
    )
  })

  it('supports arrow, Home, and End keyboard navigation between sections', async () => {
    fetch.mockResolvedValueOnce(response(client))
    renderClientInfo()
    await screen.findByRole('heading', { name: 'Alice Smith' })

    const overviewTab = screen.getByRole('tab', { name: 'Overview' })
    fireEvent.keyDown(overviewTab, { key: 'ArrowRight' })
    expect(screen.getByRole('tab', { name: 'Timeline' })).toHaveAttribute('aria-selected', 'true')

    fireEvent.keyDown(screen.getByRole('tab', { name: 'Timeline' }), { key: 'ArrowLeft' })
    expect(screen.getByRole('tab', { name: 'Overview' })).toHaveAttribute('aria-selected', 'true')

    fireEvent.keyDown(screen.getByRole('tab', { name: 'Overview' }), { key: 'End' })
    expect(screen.getByRole('tab', { name: 'Documents' })).toHaveAttribute('aria-selected', 'true')

    fireEvent.keyDown(screen.getByRole('tab', { name: 'Documents' }), { key: 'Home' })
    expect(screen.getByRole('tab', { name: 'Overview' })).toHaveAttribute('aria-selected', 'true')

    fireEvent.keyDown(screen.getByRole('tab', { name: 'Overview' }), { key: 'Enter' })
    expect(screen.getByRole('tab', { name: 'Overview' })).toHaveAttribute('aria-selected', 'true')
  })

  it('shows a fallback planning stage in the timeline', async () => {
    fetch.mockResolvedValueOnce(response({ ...client, timeline: null }))
    renderClientInfo()
    await screen.findByRole('heading', { name: 'Alice Smith' })

    fireEvent.click(screen.getByRole('tab', { name: 'Timeline' }))
    expect(screen.getByRole('tabpanel')).toHaveTextContent('Planning stage: Not provided')
  })
})

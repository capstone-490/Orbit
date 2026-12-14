// 50% or more AI-generated code
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, test, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import { getMyAdvisorProfile } from '../../api/advisors'
import { listClients } from '../../api/clients'
import { listMeetings, rescheduleMeeting } from '../../api/meetings'
import { listTasks } from '../../api/tasks'
import AdvisorDashboard from '../../pages/AdvisorDashboard'

vi.mock('../../api/advisors', () => ({
  getMyAdvisorProfile: vi.fn(),
}))

vi.mock('../../api/clients', () => ({
  listClients: vi.fn(),
}))
vi.mock('../../api/meetings', () => ({
  listMeetings: vi.fn(),
  rescheduleMeeting: vi.fn(),
}))
vi.mock('../../api/tasks', () => ({
  listTasks: vi.fn(),
  updateTask: vi.fn(),
}))
vi.mock('../../hooks/usePriorityActions', () => ({
  usePriorityActions: () => ({
    actions: [],
    total: 0,
    loading: false,
    error: '',
    retry: vi.fn(),
    completeAction: vi.fn(),
    aiStatus: 'disabled',
    suggestions: [],
    approveSuggestion: vi.fn(),
    dismissSuggestion: vi.fn(),
    refreshSuggestions: vi.fn(),
    aiEnabled: true,
    setAiEnabled: vi.fn(),
  }),
}))

const MEETING_ID = '0195a1b2-c3d4-7e5f-8a9b-000000000042'
const CLIENT_ID = '0195a1b2-c3d4-7e5f-8a9b-000000000101'
const TASK_ID = '0195a1b2-c3d4-7e5f-8a9b-000000000201'

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

describe('AdvisorDashboard', () => {
  test('loads authenticated advisor data and displays real meetings, tasks, and clients', async () => {
    listMeetings.mockResolvedValue([
      {
        id: MEETING_ID,
        client_id: CLIENT_ID,
        title: 'Portfolio Review',
        scheduled_at: new Date(Date.now() + 2 * 24 * 60 * 60 * 1000).toISOString(),
        ends_at: new Date(Date.now() + 2 * 24 * 60 * 60 * 1000 + 30 * 60 * 1000).toISOString(),
        duration_minutes: 30,
        completion_status: 'scheduled',
        client_display_name: 'Sarah Smith',
        category: 'Consultation',
        agenda: 'Review Q4 allocations',
        location_or_platform: 'Google Meet',
        meeting_url: null,
      },
    ])
    listTasks.mockResolvedValue([
      {
        id: TASK_ID,
        title: 'Call client',
        client_id: CLIENT_ID,
        client_display_name: 'Sarah Smith',
        due_at: '2026-10-25T16:00:00Z',
        task_status: 'todo',
        version: 1,
      },
    ])
    listClients.mockResolvedValue([
      {
        id: CLIENT_ID,
        display_name: 'Sarah Smith',
        created_at: new Date().toISOString(),
      },
    ])

    getMyAdvisorProfile.mockResolvedValue({
      timezone: 'America/Toronto',
    })

    render(
      <MemoryRouter>
        <AdvisorDashboard />
      </MemoryRouter>,
    )

    expect(await screen.findByText('Call client')).toBeInTheDocument()
    expect(screen.getAllByText('Sarah Smith')).toHaveLength(2)
    expect(screen.getByText('30 min')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Reschedule' })).toBeInTheDocument()
    expect(screen.getByText('TOTAL CLIENTS')).toBeInTheDocument()

    await waitFor(() => {
      expect(listTasks).toHaveBeenCalledWith(
        expect.objectContaining({ task_type: 'general', limit: 200 }),
      )
      expect(listMeetings).toHaveBeenCalledWith(expect.objectContaining({ limit: 200 }))
      expect(listClients).toHaveBeenCalledWith(expect.objectContaining({ limit: 200 }))
    })
  })

  test('shows an error when dashboard API requests fail', async () => {
    listTasks.mockRejectedValue(new Error('Failed to fetch dashboard data'))
    listMeetings.mockResolvedValue([])
    listClients.mockResolvedValue([])

    getMyAdvisorProfile.mockResolvedValue({
      timezone: 'America/Toronto',
    })
    render(
      <MemoryRouter>
        <AdvisorDashboard />
      </MemoryRouter>,
    )

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Could not load dashboard data: Failed to fetch dashboard data',
    )
  })

  test('refreshes the meeting schedule after a successful reschedule', async () => {
    const originalMeeting = {
      id: MEETING_ID,
      client_id: CLIENT_ID,
      title: 'Portfolio Review',
      scheduled_at: new Date(Date.now() + 2 * 24 * 60 * 60 * 1000).toISOString(),
      ends_at: new Date(Date.now() + 2 * 24 * 60 * 60 * 1000 + 30 * 60 * 1000).toISOString(),
      duration_minutes: 30,
      completion_status: 'scheduled',
      client_display_name: 'Sarah Smith',
    }
    listMeetings.mockResolvedValueOnce([originalMeeting]).mockResolvedValueOnce([
      {
        ...originalMeeting,
        scheduled_at: '2030-10-26T18:30:00Z',
        ends_at: '2030-10-26T19:00:00Z',
        completion_status: 'rescheduled',
      },
    ])
    rescheduleMeeting.mockResolvedValue({
      id: MEETING_ID,
      scheduled_at: '2030-10-26T18:30:00Z',
      ends_at: '2030-10-26T19:00:00Z',
    })
    listTasks.mockResolvedValue([])
    listClients.mockResolvedValue([])

    getMyAdvisorProfile.mockResolvedValue({
      timezone: 'America/Toronto',
    })

    render(
      <MemoryRouter>
        <AdvisorDashboard />
      </MemoryRouter>,
    )

    const rescheduleButton = await screen.findByRole('button', { name: 'Reschedule' })
    fireEvent.click(rescheduleButton)
    expect(screen.getByRole('dialog')).toBeInTheDocument()

    const today = new Date()
    const futureDate = new Date(today)
    futureDate.setDate(futureDate.getDate() + 7)
    if (
      futureDate.getMonth() !== today.getMonth() ||
      futureDate.getFullYear() !== today.getFullYear()
    ) {
      fireEvent.click(screen.getByRole('button', { name: /next month/i }))
    }

    const dateString = [
      futureDate.getFullYear(),
      String(futureDate.getMonth() + 1).padStart(2, '0'),
      String(futureDate.getDate()).padStart(2, '0'),
    ].join('-')
    const dateCell = document.querySelector(
      `[data-day="${dateString}"]:not([data-hidden="true"]):not([data-outside="true"])`,
    )
    expect(dateCell).not.toBeNull()
    const dateButton = dateCell.querySelector('button')
    expect(dateButton).not.toBeNull()
    expect(dateButton).toBeEnabled()
    fireEvent.click(dateButton)

    fireEvent.change(screen.getByLabelText('New start time'), { target: { value: '14:30' } })
    fireEvent.click(screen.getByRole('button', { name: 'Confirm Reschedule' }))

    await waitFor(() => {
      expect(rescheduleMeeting).toHaveBeenCalledOnce()
      expect(listMeetings).toHaveBeenCalledTimes(2)
    })
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
  })
})

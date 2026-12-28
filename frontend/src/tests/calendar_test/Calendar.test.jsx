//Above 50% AI generated
// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import { listMyBookingLinks } from '../../api/advisors'
import { listClients } from '../../api/clients'
import { createMeeting, getGoogleConnectionStatus, listMeetings } from '../../api/meetings'
import Calendar from '../../pages/Calendar'

vi.mock('../../api/advisors', () => ({
  listMyBookingLinks: vi.fn(),
}))
vi.mock('../../api/clients', () => ({
  listClients: vi.fn(),
}))
vi.mock('../../api/meetings', () => ({
  listMeetings: vi.fn(),
  createMeeting: vi.fn(),
  getGoogleConnectionStatus: vi.fn(),
  GOOGLE_AUTHORIZE_URL: '/api/v2/integrations/google/authorize',
}))

const at = (h, m = 0) => {
  const date = new Date()
  date.setHours(h, m, 0, 0)
  return date
}

const makeMeeting = (over = {}) => ({
  id: 'meeting-1',
  client_id: 'client-1',
  client_display_name: 'John Lee',
  title: 'Investment Education',
  category: 'investment',
  scheduled_at: at(15).toISOString(),
  ends_at: at(16).toISOString(),
  duration_minutes: 60,
  completion_status: 'scheduled',
  meeting_url: null,
  ...over,
})

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date(2026, 10, 13, 12, 0, 0))
  getGoogleConnectionStatus.mockResolvedValue({ connected: true })
  listMyBookingLinks.mockResolvedValue([
    {
      id: 'link-1',
      public_token: 'intro-token',
      title: 'Intro',
      meeting_type_slug: 'corporate_introduction',
      meeting_type_title: 'Corporate Introduction',
      duration_minutes: 30,
    },
  ])
  listClients.mockResolvedValue([])
  listMeetings.mockResolvedValue([])
})

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  vi.clearAllMocks()
})

describe('Calendar', () => {
  it('renders scheduled sessions and busy calendar blocks', async () => {
    listMeetings.mockResolvedValue([
      makeMeeting({ id: 'm-1' }),
      makeMeeting({
        id: 'm-2',
        client_id: null,
        client_display_name: null,
        title: 'Blocked Time',
        category: 'busy',
        scheduled_at: at(12, 30).toISOString(),
        ends_at: at(13, 30).toISOString(),
      }),
    ])

    render(<Calendar />)

    expect((await screen.findAllByText(/John Lee/)).length).toBeGreaterThan(0)
    expect(screen.getByText(/Busy/)).toBeInTheDocument()
  })

  it('uses a default style when a session has an unknown category', async () => {
    listMeetings.mockResolvedValue([
      makeMeeting({ category: 'does_not_exist', client_display_name: 'Unknown Type' }),
    ])
    render(<Calendar />)
    expect((await screen.findAllByText(/Unknown Type/)).length).toBeGreaterThan(0)
  })

  it('counts scheduled sessions but excludes busy blocks from meeting statistics', async () => {
    listMeetings.mockResolvedValue([
      makeMeeting({ id: 'm-1' }),
      makeMeeting({
        id: 'm-2',
        client_id: null,
        client_display_name: null,
        category: 'busy',
        scheduled_at: at(12, 30).toISOString(),
        ends_at: at(13, 30).toISOString(),
      }),
    ])

    render(<Calendar />)
    await userEvent.click(screen.getByRole('tab', { name: 'Day' }))
    expect(await screen.findByText(/1 scheduled appointment · 1h meeting time/)).toBeInTheDocument()
  })

  it('displays a Join Meet link when a session has a meeting URL', async () => {
    listMeetings.mockResolvedValue([
      makeMeeting({ meeting_url: 'https://meet.google.com/abc-defg-hij' }),
    ])
    render(<Calendar />)
    const link = await screen.findByRole('link', { name: /join meet/i })
    expect(link).toHaveAttribute('href', 'https://meet.google.com/abc-defg-hij')
  })

  it('offers the matching presentation in calendar meetings and the upcoming list', async () => {
    listMeetings.mockResolvedValue([makeMeeting({ category: 'insurance' })])

    render(<Calendar />)

    expect(
      await screen.findAllByRole('button', {
        name: 'Open Insurance Education presentation',
      }),
    ).not.toHaveLength(0)
  })

  it("offers to connect when Google isn't connected", async () => {
    getGoogleConnectionStatus.mockResolvedValue({ connected: false })
    render(<Calendar />)
    expect(await screen.findByText(/connect google calendar/i)).toBeInTheDocument()
  })

  it('shows an error banner and recovers on Retry', async () => {
    listMeetings.mockRejectedValueOnce(new Error('boom')).mockResolvedValueOnce([])
    render(<Calendar />)
    expect(await screen.findByText(/couldn't load appointments/i)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }))
    await waitFor(() => expect(screen.queryByText(/couldn't load appointments/i)).toBeNull())
  })

  it('shows how many sessions are booked this month and exposes the public booking link', async () => {
    listMeetings.mockResolvedValue([makeMeeting({ id: 'm-1' }), makeMeeting({ id: 'm-2' })])
    render(<Calendar />)
    expect(await screen.findByText(/2 Booked this month/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /\/book-meeting\/intro-token/i })).toBeInTheDocument()
  })

  it('navigates between months with Previous, Next and Today', async () => {
    render(<Calendar />)
    expect(screen.getByRole('heading', { name: 'November 2026' })).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Next' }))
    expect(screen.getByRole('heading', { name: 'December 2026' })).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Previous' }))
    fireEvent.click(screen.getByRole('button', { name: 'Previous' }))
    expect(screen.getByRole('heading', { name: 'October 2026' })).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Today' }))
    expect(screen.getByRole('heading', { name: 'November 2026' })).toBeInTheDocument()
    await screen.findByText('Nothing scheduled.')
  })

  it('shows the week range and moves one week at a time', async () => {
    render(<Calendar />)
    fireEvent.click(screen.getByRole('tab', { name: 'Week' }))
    expect(screen.getByRole('tab', { name: 'Week' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('heading', { name: /Nov 8 . Nov 14, 2026/ })).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Next' }))
    expect(screen.getByRole('heading', { name: /Nov 15 . Nov 21, 2026/ })).toBeInTheDocument()
    await screen.findByText('Nothing scheduled.')
  })

  it('shows "No scheduled appointments" on an empty day', async () => {
    render(<Calendar />)
    fireEvent.click(screen.getByRole('tab', { name: 'Day' }))
    expect(await screen.findByText('No scheduled appointments')).toBeInTheDocument()
  })

  it('creates a new meeting from the modal and refreshes the calendar', async () => {
    createMeeting.mockResolvedValue(makeMeeting({ id: 'm-created', title: 'Portfolio Check-In' }))
    render(<Calendar />)
    await screen.findByText('Nothing scheduled.')

    fireEvent.click(screen.getByRole('button', { name: '+ New meeting' }))
    fireEvent.change(screen.getByLabelText(/Title/), { target: { value: 'Portfolio Check-In' } })
    fireEvent.click(screen.getByRole('button', { name: 'Create Meeting' }))

    await waitFor(() => {
      expect(createMeeting).toHaveBeenCalledWith(
        expect.objectContaining({
          title: 'Portfolio Check-In',
          meeting_mode: 'video',
          is_busy: true,
        }),
      )
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
  })
})

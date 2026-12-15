// 50% or more AI-generated code
// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import { createMeeting, listMeetings, updateMeetingStatus } from '../api/meetings'
import ClientMeetings from '../components/client_profile/ClientMeetings'

vi.mock('../api/meetings', () => ({
  listMeetings: vi.fn(),
  createMeeting: vi.fn(),
  updateMeetingStatus: vi.fn(),
}))

const CLIENT_ID = '0195a1b2-c3d4-7e5f-8a9b-000000000004'
const CLIENT = { id: CLIENT_ID, display_name: 'Alice Smith' }

const DAY = 24 * 60 * 60 * 1000
const fromNow = (days) => new Date(Date.now() + days * DAY).toISOString()

describe('ClientMeetings', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  afterEach(() => {
    cleanup()
  })

  it('loads and displays client meetings with meet links and status selector', async () => {
    listMeetings.mockResolvedValue([
      {
        id: 'meeting-1',
        title: 'Portfolio Review',
        scheduled_at: fromNow(3),
        duration_minutes: 45,
        meeting_mode: 'video',
        location_or_platform: 'Google Meet',
        agenda: 'Review RRSP contributions',
        completion_status: 'scheduled',
        meeting_url: 'https://meet.google.com/abc-defg-hij',
      },
      {
        id: 'meeting-2',
        title: 'Initial Intro',
        scheduled_at: fromNow(-2),
        duration_minutes: 60,
        meeting_mode: 'phone',
        location_or_platform: null,
        agenda: null,
        completion_status: 'completed',
        meeting_url: null,
      },
    ])

    render(<ClientMeetings client={CLIENT} clientId={CLIENT_ID} />)

    expect(await screen.findByText('Portfolio Review')).toBeInTheDocument()
    expect(screen.getByText('Review RRSP contributions')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Join Meeting' })).toHaveAttribute(
      'href',
      'https://meet.google.com/abc-defg-hij',
    )
    expect(screen.getByText('Initial Intro')).toBeInTheDocument()
    expect(screen.getByLabelText('Status for Portfolio Review')).toHaveValue('scheduled')
    expect(screen.getByLabelText('Status for Initial Intro')).toHaveValue('completed')

    expect(listMeetings).toHaveBeenCalledWith({
      client_id: CLIENT_ID,
      limit: 100,
      signal: expect.any(AbortSignal),
    })
  })

  it('offers the matching presentation for presentation meetings', async () => {
    listMeetings.mockResolvedValue([
      {
        id: 'meeting-investment',
        title: 'Investment Education',
        category: 'investment',
        completion_status: 'scheduled',
      },
    ])

    render(<ClientMeetings client={CLIENT} clientId={CLIENT_ID} />)

    expect(
      await screen.findByRole('button', {
        name: 'Open Investment Education presentation',
      }),
    ).toBeInTheDocument()
  })

  it('updates a meeting completion status via PATCH', async () => {
    listMeetings.mockResolvedValue([
      {
        id: 'meeting-1',
        title: 'Portfolio Review',
        scheduled_at: fromNow(1),
        duration_minutes: 30,
        meeting_mode: 'video',
        completion_status: 'scheduled',
      },
    ])
    updateMeetingStatus.mockResolvedValue({
      id: 'meeting-1',
      completion_status: 'completed',
    })

    render(<ClientMeetings client={CLIENT} clientId={CLIENT_ID} />)

    const select = await screen.findByLabelText('Status for Portfolio Review')
    fireEvent.change(select, { target: { value: 'completed' } })

    await waitFor(() => {
      expect(updateMeetingStatus).toHaveBeenCalledWith('meeting-1', 'completed')
      expect(select).toHaveValue('completed')
    })
  })

  it('schedules a new meeting from the inline form', async () => {
    listMeetings.mockResolvedValue([])
    const created = {
      id: 'meeting-new',
      title: 'Tax Planning Session',
      scheduled_at: '2026-12-20T15:00:00.000Z',
      duration_minutes: 60,
      meeting_mode: 'video',
      agenda: 'Discuss TFSA room',
      completion_status: 'scheduled',
    }
    createMeeting.mockResolvedValue(created)

    render(<ClientMeetings client={CLIENT} clientId={CLIENT_ID} />)

    await screen.findByText('No meetings yet')
    fireEvent.click(screen.getByRole('button', { name: '+ Schedule Meeting' }))

    fireEvent.change(screen.getByLabelText(/Meeting title/i), {
      target: { value: 'Tax Planning Session' },
    })
    fireEvent.change(screen.getByLabelText(/Date/), { target: { value: '2026-12-20' } })
    fireEvent.change(screen.getByLabelText(/Start time/i), { target: { value: '10:00' } })
    fireEvent.change(screen.getByLabelText('Session type'), {
      target: { value: 'investment' },
    })
    fireEvent.change(screen.getByLabelText('Duration'), { target: { value: '60' } })
    fireEvent.change(screen.getByLabelText(/Agenda/i), {
      target: { value: 'Discuss TFSA room' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Save Meeting' }))

    expect(await screen.findByText('Tax Planning Session')).toBeInTheDocument()
    expect(createMeeting).toHaveBeenCalledWith(
      expect.objectContaining({
        title: 'Tax Planning Session',
        client_id: CLIENT_ID,
        meeting_mode: 'video',
        category: 'investment',
        agenda: 'Discuss TFSA room',
        is_busy: true,
        create_google_meet: false,
      }),
    )
    const [{ start_at, end_at }] = createMeeting.mock.calls[0]
    expect((new Date(end_at) - new Date(start_at)) / 60_000).toBe(60)
  })

  it('shows empty state when no meetings exist', async () => {
    listMeetings.mockResolvedValue([])
    render(<ClientMeetings client={CLIENT} clientId={CLIENT_ID} />)
    expect(
      await screen.findByText('No meetings yet'),
    ).toBeInTheDocument()
  })

  it('shows a loading message, then an error when meetings cannot load', async () => {
    listMeetings.mockRejectedValue(new Error('Unable to load meetings.'))
    render(<ClientMeetings client={CLIENT} clientId={CLIENT_ID} />)
    expect(screen.getByRole('status')).toHaveTextContent('Loading meetings')
    expect(await screen.findByRole('alert')).toHaveTextContent('Unable to load meetings.')
  })

  it('displays conflict error when scheduling overlaps', async () => {
    listMeetings.mockResolvedValue([])
    const conflict = new Error('Conflict')
    conflict.status = 409
    createMeeting.mockRejectedValue(conflict)

    render(<ClientMeetings client={CLIENT} clientId={CLIENT_ID} />)
    await screen.findByText('No meetings yet')

    fireEvent.click(screen.getByRole('button', { name: '+ Schedule Meeting' }))
    fireEvent.change(screen.getByLabelText(/Meeting title/i), {
      target: { value: 'Overlap Call' },
    })
    fireEvent.change(screen.getByLabelText(/Date/), { target: { value: '2026-12-20' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save Meeting' }))

    const section = screen.getByRole('region', { name: 'Client Meetings' })
    expect(await within(section).findByRole('alert')).toHaveTextContent(
      'This slot conflicts with an existing meeting or booking.',
    )
  })
})

// 50% or more AI-generated code
import { cleanup, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import ClientMeetings from '../components/client_profile/ClientMeetings'
import { getCurrentAdvisor } from '../services/AuthApi'
import { getClientMeetings } from '../services/MeetingApi'

vi.mock('../services/AuthApi', () => ({ getCurrentAdvisor: vi.fn() }))
vi.mock('../services/MeetingApi', async (importOriginal) => ({
  ...(await importOriginal()),
  getClientMeetings: vi.fn(),
}))

const DAY = 24 * 60 * 60 * 1000
const fromNow = (days) => new Date(Date.now() + days * DAY).toISOString()

describe('ClientMeetings', () => {
  beforeEach(() => {
    getCurrentAdvisor.mockResolvedValue({ id: 7 })
  })

  afterEach(() => {
    cleanup()
    vi.clearAllMocks()
  })

  it('shows the next meeting with its Meet link and the previous meetings', async () => {
    getClientMeetings.mockResolvedValue([
      {
        id: 1,
        meeting_date: fromNow(3),
        duration_minutes: 45,
        completion_status: 'Scheduled',
        meeting_uri: 'https://meet.google.com/abc-defg-hij',
      },
      { id: 2, meeting_date: fromNow(-2), duration_minutes: 60, completion_status: 'Completed' },
      { id: 3, meeting_date: fromNow(-10), completion_status: 'Cancelled' },
      { id: 4, meeting_date: fromNow(-1), completion_status: 'Scheduled' },
    ])
    render(<ClientMeetings clientId={4} />)

    const next = await screen.findByRole('region', { name: 'Next meeting' })
    expect(within(next).getByRole('link', { name: 'Join Google Meet' })).toHaveAttribute(
      'href',
      'https://meet.google.com/abc-defg-hij',
    )
    expect(within(next).getByText(/–/)).toBeInTheDocument()
    expect(getClientMeetings).toHaveBeenCalledWith(7, 4)

    const previous = screen.getByRole('region', { name: 'Previous meetings' })
    const items = within(previous).getAllByRole('listitem')
    expect(items.map((item) => item.lastChild.textContent)).toEqual([
      'Not marked complete',
      'Completed',
      'Cancelled',
    ])
  })

  it('shows empty states', async () => {
    getClientMeetings.mockResolvedValue([])
    render(<ClientMeetings clientId="4" />)

    expect(await screen.findByText('No upcoming meeting scheduled.')).toBeInTheDocument()
    expect(screen.getByText('No previous meetings.')).toBeInTheDocument()
  })

  it('shows a loading message, then an error when meetings cannot load', async () => {
    getClientMeetings.mockRejectedValue(new Error('Unable to load meetings.'))
    render(<ClientMeetings clientId={4} />)

    expect(screen.getByRole('status')).toHaveTextContent('Loading meetings')
    expect(await screen.findByRole('alert')).toHaveTextContent('Unable to load meetings.')
  })
})

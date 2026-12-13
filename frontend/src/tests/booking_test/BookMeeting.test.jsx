// Below 50% AI-generated
// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import {
  acquireSlotHold,
  cancelPublicBooking,
  confirmBooking,
  getMonthlyAvailability,
  reschedulePublicBooking,
} from '../../api/publicBooking'
import BookMeeting from '../../pages/BookMeeting'

vi.mock('../../api/publicBooking', () => ({
  getMonthlyAvailability: vi.fn(),
  acquireSlotHold: vi.fn(),
  confirmBooking: vi.fn(),
  reschedulePublicBooking: vi.fn(),
  cancelPublicBooking: vi.fn(),
}))

const PUBLIC_TOKEN = 'intro-token-123'
const BOOKING_ID = '0195a1b2-c3d4-7e5f-8a9b-555555555555'
const CANCEL_TOKEN = 'cancel-token-1234567890abcdef'

const SLOT = {
  start_at: '2026-11-19T15:30:00.000Z',
  end_at: '2026-11-19T16:00:00.000Z',
  duration_minutes: 30,
}

const AVAILABILITY = {
  advisor_display_name: 'Alex Advisor',
  meeting_type: {
    slug: 'corporate_introduction',
    title: 'Corporate Introduction',
    description: 'Introductory meeting',
    duration_minutes: 30,
    meeting_mode: 'video',
  },
  days: [
    {
      calendar_date: '2026-11-19',
      total_available_slots: 1,
      earliest_slot_start: SLOT.start_at,
      slots: [SLOT],
    },
  ],
}

let dialogMethodDescriptors = {}

function renderBookMeeting(initialUrl = `/book-meeting/${PUBLIC_TOKEN}`) {
  return render(
    <MemoryRouter initialEntries={[initialUrl]}>
      <Routes>
        <Route path="/book-meeting" element={<BookMeeting />} />
        <Route path="/book-meeting/:publicToken" element={<BookMeeting />} />
        <Route path="/login" element={<p>Login Page</p>} />
      </Routes>
    </MemoryRouter>,
  )
}

function clickCalendarDay(dateKey) {
  const cell = document.querySelector(
    `[data-day="${dateKey}"]:not([data-hidden="true"]):not([data-outside="true"])`,
  )
  expect(cell).not.toBeNull()
  const btn = cell.querySelector('button')
  expect(btn).toBeEnabled()
  fireEvent.click(btn)
}

beforeEach(() => {
  dialogMethodDescriptors = {}
  for (const method of ['showModal', 'close']) {
    dialogMethodDescriptors[method] = Object.getOwnPropertyDescriptor(
      HTMLDialogElement.prototype,
      method,
    )
  }
  Object.defineProperty(HTMLDialogElement.prototype, 'showModal', {
    configurable: true,
    value() {
      this.setAttribute('open', '')
    },
  })
  Object.defineProperty(HTMLDialogElement.prototype, 'close', {
    configurable: true,
    value() {
      this.removeAttribute('open')
      this.dispatchEvent(new Event('close'))
    },
  })
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date(2026, 10, 10, 12, 0, 0))
  vi.clearAllMocks()
  getMonthlyAvailability.mockResolvedValue(AVAILABILITY)
  acquireSlotHold.mockResolvedValue({
    booking_id: BOOKING_ID,
    status: 'HELD',
    start_at: SLOT.start_at,
    end_at: SLOT.end_at,
    hold_expires_at: new Date(2026, 10, 10, 12, 5, 0).toISOString(),
  })
  confirmBooking.mockResolvedValue({
    booking_id: BOOKING_ID,
    status: 'CONFIRMED',
    start_at: SLOT.start_at,
    end_at: SLOT.end_at,
    prospect_timezone: 'America/Toronto',
    meeting_topic: 'RRSP review',
    cancel_token: CANCEL_TOKEN,
  })
  reschedulePublicBooking.mockResolvedValue({
    booking_id: BOOKING_ID,
    status: 'CONFIRMED',
    start_at: SLOT.start_at,
    end_at: SLOT.end_at,
  })
  cancelPublicBooking.mockResolvedValue({
    booking_id: BOOKING_ID,
    status: 'CANCELLED',
    start_at: SLOT.start_at,
    end_at: SLOT.end_at,
    cancelled_at: new Date(2026, 10, 10, 12, 1, 0).toISOString(),
  })
})

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  for (const method of ['showModal', 'close']) {
    const descriptor = dialogMethodDescriptors[method]
    if (descriptor) {
      Object.defineProperty(HTMLDialogElement.prototype, method, descriptor)
    } else {
      delete HTMLDialogElement.prototype[method]
    }
  }
})

describe('BookMeeting (v2)', () => {
  it('prompts for a booking link token when opened without one and loads availability once entered', async () => {
    renderBookMeeting('/book-meeting')

    expect(
      screen.getByRole('heading', { name: /enter your advisor's booking link token/i }),
    ).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText(/booking link or token/i), {
      target: { value: `https://orbit.ca/book-meeting/${PUBLIC_TOKEN}` },
    })
    fireEvent.click(screen.getByRole('button', { name: /load availability/i }))

    expect(
      await screen.findByRole('heading', { name: 'Book with Alex Advisor' }),
    ).toBeInTheDocument()
    expect(getMonthlyAvailability).toHaveBeenCalledWith(
      PUBLIC_TOKEN,
      expect.objectContaining({ year: 2026, month: 11 }),
    )
  })

  it('acquires a slot hold, confirms the booking, and displays the management token', async () => {
    renderBookMeeting()

    expect(
      await screen.findByRole('heading', { name: 'Book with Alex Advisor' }),
    ).toBeInTheDocument()
    clickCalendarDay('2026-11-19')

    const slotButtons = document.querySelectorAll('.time-slots button')
    expect(slotButtons).toHaveLength(1)
    fireEvent.click(slotButtons[0])

    fireEvent.click(screen.getByRole('button', { name: /continue to details/i }))

    expect(await screen.findByRole('heading', { name: 'Your Contact Details' })).toBeInTheDocument()
    expect(acquireSlotHold).toHaveBeenCalledWith(
      PUBLIC_TOKEN,
      expect.objectContaining({
        start_at: SLOT.start_at,
        end_at: SLOT.end_at,
        idempotency_key: expect.any(String),
      }),
    )

    fireEvent.change(screen.getByLabelText(/First Name/i), { target: { value: 'Daniel' } })
    fireEvent.change(screen.getByLabelText(/Last Name/i), { target: { value: 'Foster' } })
    fireEvent.change(screen.getByLabelText(/Email Address/i), {
      target: { value: 'Daniel@Example.com' },
    })
    fireEvent.change(screen.getByLabelText(/Phone Number/i), { target: { value: '514-555-0167' } })
    fireEvent.change(screen.getByLabelText(/Meeting Topic/i), { target: { value: 'RRSP review' } })

    fireEvent.click(screen.getByRole('button', { name: /confirm & schedule meeting/i }))

    expect(await screen.findByRole('heading', { name: 'Meeting Confirmed' })).toBeInTheDocument()
    expect(screen.getByText(CANCEL_TOKEN)).toBeInTheDocument()
    expect(confirmBooking).toHaveBeenCalledWith(PUBLIC_TOKEN, BOOKING_ID, {
      email: 'daniel@example.com',
      full_name: 'Daniel Foster',
      phone: '514-555-0167',
      company_name: null,
      meeting_topic: 'RRSP review',
      prospect_notes: null,
    })
  })

  it('shows a conflict error when the chosen slot is already held', async () => {
    const conflict = new Error('Conflict')
    conflict.status = 409
    acquireSlotHold.mockRejectedValueOnce(conflict)

    renderBookMeeting()
    await screen.findByRole('heading', { name: 'Book with Alex Advisor' })
    clickCalendarDay('2026-11-19')
    fireEvent.click(document.querySelector('.time-slots button'))
    fireEvent.click(screen.getByRole('button', { name: /continue to details/i }))

    expect(await screen.findByRole('alert')).toHaveTextContent(/just reserved by someone else/i)
  })

  it('cancels an existing booking in self-service manage mode', async () => {
    renderBookMeeting(`/book-meeting/${PUBLIC_TOKEN}?action=manage#cancel_token=${CANCEL_TOKEN}`)

    expect(screen.getByRole('heading', { name: /manage your appointment/i })).toBeInTheDocument()
    await screen.findByRole('heading', { name: 'Book with Alex Advisor' })
    fireEvent.click(screen.getByRole('button', { name: /cancel booking/i }))
    expect(screen.getByLabelText(/Cancellation Token/i)).toHaveValue(CANCEL_TOKEN)

    fireEvent.change(screen.getByLabelText(/Reason for cancellation/i), {
      target: { value: 'Schedule changed' },
    })
    fireEvent.click(screen.getByRole('button', { name: /Cancel Appointment/i }))

    await waitFor(() => {
      expect(cancelPublicBooking).toHaveBeenCalledWith({
        cancel_token: CANCEL_TOKEN,
        reason: 'Schedule changed',
      })
    })
    const confirmation = await screen.findByRole('dialog', {
      name: /your meeting has been cancelled/i,
    })
    expect(confirmation).toHaveTextContent('Corporate Introduction')
    expect(confirmation).toHaveTextContent('Thu, Nov 19, 2026')
    expect(confirmation).toHaveTextContent('30 minutes')
    expect(confirmation).toHaveTextContent('Video consultation')

    fireEvent.click(within(confirmation).getByRole('button', { name: 'Done' }))
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
  })

  it('switches back to rescheduling after selecting cancellation', async () => {
    renderBookMeeting(`/book-meeting/${PUBLIC_TOKEN}?action=manage#cancel_token=${CANCEL_TOKEN}`)

    await screen.findByRole('heading', { name: 'Book with Alex Advisor' })
    fireEvent.click(screen.getByRole('button', { name: /cancel booking/i }))

    const rescheduleButton = screen.getByRole('button', { name: /reschedule/i })
    fireEvent.click(rescheduleButton)

    expect(rescheduleButton).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByRole('button', { name: /Confirm New Time/i })).toBeInTheDocument()
  })

  it('shows fallback appointment details when opened with only a cancellation token', async () => {
    renderBookMeeting(`/book-meeting?action=manage#cancel_token=${CANCEL_TOKEN}`)

    expect(screen.getByLabelText(/Cancellation Token/i)).toHaveValue(CANCEL_TOKEN)
    fireEvent.click(screen.getByRole('button', { name: /Cancel Appointment/i }))

    const confirmation = await screen.findByRole('dialog', {
      name: /your meeting has been cancelled/i,
    })
    expect(confirmation).toHaveTextContent('Your appointment has been cancelled.')
    expect(confirmation).toHaveTextContent('See your booking confirmation')
    expect(confirmation).toHaveTextContent('Not available')
  })

  it('reschedules an existing booking when a public booking token is present', async () => {
    renderBookMeeting(`/book-meeting/${PUBLIC_TOKEN}?action=manage#cancel_token=${CANCEL_TOKEN}`)

    expect(
      await screen.findByRole('heading', { name: 'Book with Alex Advisor' }),
    ).toBeInTheDocument()
    expect(screen.getByLabelText(/Booking Management Token/i)).toHaveValue(CANCEL_TOKEN)

    clickCalendarDay('2026-11-19')
    fireEvent.click(document.querySelector('.time-slots button'))
    fireEvent.click(screen.getByRole('button', { name: /Confirm New Time/i }))

    await waitFor(() => {
      expect(reschedulePublicBooking).toHaveBeenCalledWith(PUBLIC_TOKEN, {
        cancel_token: CANCEL_TOKEN,
        start_at: SLOT.start_at,
        end_at: SLOT.end_at,
      })
    })
    const confirmation = await screen.findByRole('dialog', {
      name: /your meeting has been rescheduled/i,
    })
    expect(confirmation).toHaveTextContent('Corporate Introduction')
    expect(confirmation).toHaveTextContent('Thu, Nov 19, 2026')
    expect(confirmation).toHaveTextContent('30 minutes')
    expect(confirmation).toHaveTextContent('Video consultation')

    fireEvent.click(within(confirmation).getByRole('button', { name: 'Done' }))
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
  })

  it('uses fallback details when rescheduling metadata is unavailable', async () => {
    getMonthlyAvailability.mockResolvedValueOnce({
      advisor_display_name: null,
      meeting_type: null,
      days: [
        {
          calendar_date: '2026-11-19',
          total_available_slots: 1,
          earliest_slot_start: SLOT.start_at,
          slots: [SLOT],
        },
      ],
    })
    renderBookMeeting(`/book-meeting/${PUBLIC_TOKEN}?action=manage#cancel_token=${CANCEL_TOKEN}`)

    await screen.findByRole('heading', { name: 'Book with Financial Advisor' })
    clickCalendarDay('2026-11-19')
    fireEvent.click(document.querySelector('.time-slots button'))
    fireEvent.click(screen.getByRole('button', { name: /Confirm New Time/i }))

    const confirmation = await screen.findByRole('dialog', {
      name: /your meeting has been rescheduled/i,
    })
    expect(confirmation).toHaveTextContent('Your new appointment with your advisor is confirmed.')
    expect(confirmation).toHaveTextContent('See your booking confirmation')
    expect(confirmation).toHaveTextContent('Not available')
  })
})

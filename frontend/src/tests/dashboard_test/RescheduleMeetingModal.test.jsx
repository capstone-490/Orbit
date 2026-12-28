import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import { rescheduleMeeting } from '../../api/meetings'
import RescheduleMeetingModal from '../../components/dashboard/RescheduleMeetingModal'

vi.mock('../../api/meetings', () => ({
  rescheduleMeeting: vi.fn(),
}))

const MEETING_ID = '0195a1b2-c3d4-7e5f-8a9b-000000000042'

const meeting = {
  id: MEETING_ID,
  clientName: 'Sarah Smith',
  time: '2030-06-01T09:00:00Z',
  durationMinutes: 45,
  completionStatus: 'scheduled',
}

const futureDate = new Date()
futureDate.setDate(futureDate.getDate() + 7)
futureDate.setHours(0, 0, 0, 0)

const formatDate = (date) =>
  `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`

const setup = () => {
  const onClose = vi.fn()
  const onSuccess = vi.fn().mockResolvedValue(undefined)
  render(<RescheduleMeetingModal meeting={meeting} onClose={onClose} onSuccess={onSuccess} />)
  return { onClose, onSuccess }
}

const selectFutureDateAndTime = () => {
  const today = new Date()
  if (
    futureDate.getMonth() !== today.getMonth() ||
    futureDate.getFullYear() !== today.getFullYear()
  ) {
    fireEvent.click(screen.getByRole('button', { name: /next month/i }))
  }
  const dateCell = document.querySelector(
    `[data-day="${formatDate(futureDate)}"]:not([data-hidden="true"]):not([data-outside="true"])`,
  )
  expect(dateCell).not.toBeNull()
  const dateButton = dateCell.querySelector('button')
  expect(dateButton).not.toBeNull()
  expect(dateButton).toBeEnabled()
  fireEvent.click(dateButton)
  fireEvent.change(screen.getByLabelText('New start time'), { target: { value: '14:30' } })
}

beforeEach(() => {
  vi.clearAllMocks()
})

afterEach(() => {
  cleanup()
})

describe('RescheduleMeetingModal', () => {
  it('renders the modal with the meeting details', () => {
    setup()
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    expect(screen.getByText(/with Sarah Smith/)).toBeInTheDocument()
    expect(screen.getByLabelText('New start time')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Confirm Reschedule' })).toBeDisabled()
  })

  it('successfully reschedules with start_at and end_at and refreshes the dashboard', async () => {
    rescheduleMeeting.mockResolvedValue({
      id: MEETING_ID,
      scheduled_at: futureDate.toISOString(),
    })
    const { onClose, onSuccess } = setup()
    selectFutureDateAndTime()
    fireEvent.click(screen.getByRole('button', { name: 'Confirm Reschedule' }))

    await waitFor(() => {
      expect(rescheduleMeeting).toHaveBeenCalledOnce()
    })

    const [meetingId, payload] = rescheduleMeeting.mock.calls[0]
    expect(meetingId).toBe(MEETING_ID)
    const start = new Date(payload.start_at)
    const end = new Date(payload.end_at)
    expect(start.getTime()).toBeGreaterThan(Date.now())
    expect(start.getHours()).toBe(14)
    expect(start.getMinutes()).toBe(30)
    expect((end - start) / 60_000).toBe(45)

    await waitFor(() => {
      expect(onSuccess).toHaveBeenCalledOnce()
      expect(onClose).toHaveBeenCalledOnce()
    })
  })

  it('displays a scheduling conflict and keeps the modal open', async () => {
    const conflict = new Error('This time slot conflicts with another meeting.')
    conflict.status = 409
    rescheduleMeeting.mockRejectedValue(conflict)
    const { onClose, onSuccess } = setup()
    selectFutureDateAndTime()
    fireEvent.click(screen.getByRole('button', { name: 'Confirm Reschedule' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'This time slot conflicts with another meeting.',
    )
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    expect(onClose).not.toHaveBeenCalled()
    expect(onSuccess).not.toHaveBeenCalled()
  })

  it('prevents submission when no date or time is selected', () => {
    setup()
    expect(screen.getByRole('button', { name: 'Confirm Reschedule' })).toBeDisabled()
    expect(rescheduleMeeting).not.toHaveBeenCalled()
  })

  it('displays API errors without closing the modal', async () => {
    rescheduleMeeting.mockRejectedValue(new Error('Server unavailable'))
    const { onClose } = setup()
    selectFutureDateAndTime()
    fireEvent.click(screen.getByRole('button', { name: 'Confirm Reschedule' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Server unavailable')
    expect(onClose).not.toHaveBeenCalled()
  })
})

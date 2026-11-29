// Substantial AI assistance used; verified with frontend tests.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import ManageBooking from '../pages/ManageBooking'
import { getManagedBooking, rescheduleManagedBooking } from '../services/BookingApi'

vi.mock('../services/BookingApi', async (importOriginal) => ({
  ...(await importOriginal()),
  getManagedBooking: vi.fn(),
  rescheduleManagedBooking: vi.fn(),
}))

vi.mock('../components/booking/DateTimeStep', () => ({
  default: ({ selectedTime, setSelectedTime, onContinue, continueLabel, continueDisabled }) => (
    <div>
      <button type="button" onClick={() => setSelectedTime('10:30 AM')}>
        Pick 10:30 AM
      </button>
      <span>{selectedTime}</span>
      <button type="button" onClick={onContinue} disabled={continueDisabled}>
        {continueLabel}
      </button>
    </div>
  ),
}))

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

describe('ManageBooking', () => {
  const renderPage = () =>
    render(
      <MemoryRouter initialEntries={['/manage-booking/one-time-secret']}>
        <Routes>
          <Route path="/manage-booking/:token" element={<ManageBooking />} />
        </Routes>
      </MemoryRouter>,
    )

  it('shows the current meeting and reschedules through the secret link', async () => {
    getManagedBooking.mockResolvedValue({
      meeting_date: '2030-05-30T10:00:00-04:00',
      advisor_name: 'Advisor One',
      duration_minutes: 30,
    })
    rescheduleManagedBooking.mockResolvedValue({ meeting_date: '2030-06-01T10:30:00-04:00' })

    renderPage()

    expect(await screen.findByText('With Advisor One')).toBeInTheDocument()
    expect(screen.getByText(/Current time:/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Pick 10:30 AM' }))
    fireEvent.click(screen.getByRole('button', { name: 'Confirm New Time' }))

    await waitFor(() => {
      expect(rescheduleManagedBooking).toHaveBeenCalledWith(
        'one-time-secret',
        '2030-05-30T10:30:00-04:00',
      )
    })
    expect(await screen.findByRole('status')).toHaveTextContent('Your meeting is now scheduled')
  })

  it('shows a generic message when the token is invalid', async () => {
    getManagedBooking.mockRejectedValue(
      new Error('This booking link is invalid or no longer available.'),
    )

    renderPage()

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'This booking link is invalid or no longer available.',
    )
  })

  it('shows the existing Meet link and refreshes it after rescheduling', async () => {
    getManagedBooking
      .mockResolvedValueOnce({
        meeting_date: '2030-05-30T10:00:00-04:00',
        advisor_name: 'Advisor One',
        duration_minutes: 30,
        meeting_uri: 'https://meet.google.com/old-link',
      })
      .mockResolvedValueOnce({ meeting_uri: 'https://meet.google.com/new-link' })
    rescheduleManagedBooking.mockResolvedValue({ meeting_date: '2030-06-01T10:30:00-04:00' })

    renderPage()

    expect(
      await screen.findByRole('link', { name: 'https://meet.google.com/old-link' }),
    ).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Pick 10:30 AM' }))
    fireEvent.click(screen.getByRole('button', { name: 'Confirm New Time' }))

    const status = await screen.findByRole('status')
    expect(getManagedBooking).toHaveBeenCalledTimes(2)
    expect(status).toHaveTextContent('https://meet.google.com/new-link')
    expect(screen.queryByText('https://meet.google.com/old-link')).not.toBeInTheDocument()
  })

  it('says when the rescheduled meeting has no Meet link and returns to booking', async () => {
    getManagedBooking.mockResolvedValue({
      meeting_date: '2030-05-30T10:00:00-04:00',
      advisor_name: 'Advisor One',
      duration_minutes: 30,
    })
    rescheduleManagedBooking.mockResolvedValue({ meeting_date: '2030-06-01T10:30:00-04:00' })

    render(
      <MemoryRouter initialEntries={['/manage-booking/one-time-secret']}>
        <Routes>
          <Route path="/manage-booking/:token" element={<ManageBooking />} />
          <Route path="/book-meeting" element={<p>Book a meeting page</p>} />
        </Routes>
      </MemoryRouter>,
    )

    fireEvent.click(await screen.findByRole('button', { name: 'Pick 10:30 AM' }))
    fireEvent.click(screen.getByRole('button', { name: 'Confirm New Time' }))

    expect(
      await screen.findByText('This meeting does not have a Google Meet link.'),
    ).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Done' }))
    expect(await screen.findByText('Book a meeting page')).toBeInTheDocument()
  })

  it('keeps the form open and shows the error when rescheduling fails', async () => {
    getManagedBooking.mockResolvedValue({
      meeting_date: '2030-05-30T10:00:00-04:00',
      advisor_name: 'Advisor One',
      duration_minutes: 30,
    })
    rescheduleManagedBooking.mockRejectedValue(new Error('That time is no longer available.'))

    renderPage()

    fireEvent.click(await screen.findByRole('button', { name: 'Pick 10:30 AM' }))
    fireEvent.click(screen.getByRole('button', { name: 'Confirm New Time' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('That time is no longer available.')
    expect(screen.getByRole('button', { name: 'Confirm New Time' })).toBeEnabled()
  })

  it('does not submit before a time is selected', async () => {
    getManagedBooking.mockResolvedValue({
      meeting_date: '2030-05-30T10:00:00-04:00',
      advisor_name: 'Advisor One',
      duration_minutes: 30,
    })

    renderPage()

    fireEvent.click(await screen.findByRole('button', { name: 'Confirm New Time' }))

    expect(rescheduleManagedBooking).not.toHaveBeenCalled()
  })

  it('ignores a response that arrives after leaving the page', async () => {
    let resolveBooking
    getManagedBooking.mockReturnValue(
      new Promise((resolve) => {
        resolveBooking = resolve
      }),
    )

    const { unmount } = renderPage()
    unmount()
    resolveBooking({ meeting_date: '2030-05-30T10:00:00-04:00', advisor_name: 'Advisor One' })

    await Promise.resolve()
    expect(screen.queryByText('With Advisor One')).not.toBeInTheDocument()
  })
})

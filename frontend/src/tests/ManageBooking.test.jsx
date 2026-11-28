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
})

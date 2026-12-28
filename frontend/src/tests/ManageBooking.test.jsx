// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, describe, expect, it } from 'vitest'
import '@testing-library/jest-dom/vitest'
import ManageBooking from '../pages/ManageBooking'

function LocationDump() {
  const location = useLocation()
  return (
    <div data-testid="dest">
      {location.pathname}
      {location.search}
      {location.hash}
    </div>
  )
}

afterEach(cleanup)

describe('ManageBooking redirect', () => {
  it('redirects /manage-booking/:token into v2 manage mode with cancel_token in the hash', () => {
    render(
      <MemoryRouter initialEntries={['/manage-booking/one-time-secret-token']}>
        <Routes>
          <Route path="/manage-booking/:token" element={<ManageBooking />} />
          <Route path="/book-meeting" element={<LocationDump />} />
        </Routes>
      </MemoryRouter>,
    )

    expect(screen.getByTestId('dest')).toHaveTextContent(
      '/book-meeting?action=manage#cancel_token=one-time-secret-token',
    )
  })

  it('preserves an optional public booking link token in the redirect path', () => {
    render(
      <MemoryRouter
        initialEntries={['/manage-booking/cancel-secret-123456?token=advisor-intro-link']}
      >
        <Routes>
          <Route path="/manage-booking/:token" element={<ManageBooking />} />
          <Route path="/book-meeting/:publicToken" element={<LocationDump />} />
        </Routes>
      </MemoryRouter>,
    )

    expect(screen.getByTestId('dest')).toHaveTextContent(
      '/book-meeting/advisor-intro-link?action=manage#cancel_token=cancel-secret-123456',
    )
  })
})

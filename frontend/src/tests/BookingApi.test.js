// Substantial AI assistance used; verified with frontend tests.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { API_BASE_URL } from '../api/client'
import {
  acquireSlotHold,
  cancelPublicBooking,
  confirmBooking,
  getMonthlyAvailability,
  getWeeklyAvailability,
  reschedulePublicBooking,
} from '../api/publicBooking'

function jsonResponse(body, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: vi.fn().mockResolvedValue(body),
  }
}

const PUBLIC_TOKEN = 'intro-token-123'
const BOOKING_ID = '0195a1b2-c3d4-7e5f-8a9b-555555555555'

describe('Public Booking API (v2)', () => {
  let fetchMock

  beforeEach(() => {
    fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('loads monthly and weekly availability without credentials', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ advisor_display_name: 'Alex', days: [] }))

    await getMonthlyAvailability(PUBLIC_TOKEN, {
      year: 2026,
      month: 12,
      viewer_timezone: 'America/Toronto',
    })
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/public/booking-links/${PUBLIC_TOKEN}/availability/monthly?year=2026&month=12&viewer_timezone=America%2FToronto`,
      expect.objectContaining({ method: 'GET', credentials: 'omit' }),
    )

    await getWeeklyAvailability(PUBLIC_TOKEN, {
      start_date: '2026-12-07',
      end_date: '2026-12-13',
    })
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/public/booking-links/${PUBLIC_TOKEN}/availability/weekly?start_date=2026-12-07&end_date=2026-12-13`,
      expect.objectContaining({ method: 'GET', credentials: 'omit' }),
    )
  })

  it('acquires a hold, confirms, reschedules, and cancels a public booking', async () => {
    const holdPayload = {
      start_at: '2026-12-10T15:00:00.000Z',
      end_at: '2026-12-10T15:30:00.000Z',
      prospect_timezone: 'America/Toronto',
      idempotency_key: 'idem-key-12345678',
    }
    fetchMock.mockResolvedValue(jsonResponse({ booking_id: BOOKING_ID, status: 'HELD' }, 201))
    await acquireSlotHold(PUBLIC_TOKEN, holdPayload)
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/public/booking-links/${PUBLIC_TOKEN}/holds`,
      expect.objectContaining({
        method: 'POST',
        credentials: 'omit',
        body: JSON.stringify(holdPayload),
      }),
    )

    const confirmPayload = { email: 'client@example.com', full_name: 'Daniel Foster' }
    fetchMock.mockResolvedValue(jsonResponse({ booking_id: BOOKING_ID, status: 'CONFIRMED' }))
    await confirmBooking(PUBLIC_TOKEN, BOOKING_ID, confirmPayload)
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/public/booking-links/${PUBLIC_TOKEN}/bookings/${BOOKING_ID}/confirm`,
      expect.objectContaining({
        method: 'POST',
        credentials: 'omit',
        body: JSON.stringify(confirmPayload),
      }),
    )

    const reschedulePayload = {
      cancel_token: 'cancel-token-1234567890',
      start_at: '2026-12-11T15:00:00.000Z',
      end_at: '2026-12-11T15:30:00.000Z',
    }
    await reschedulePublicBooking(PUBLIC_TOKEN, reschedulePayload)
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/public/booking-links/${PUBLIC_TOKEN}/reschedule`,
      expect.objectContaining({
        method: 'POST',
        credentials: 'omit',
        body: JSON.stringify(reschedulePayload),
      }),
    )

    await cancelPublicBooking({ cancel_token: 'cancel-token-1234567890' })
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/public/booking-links/cancel`,
      expect.objectContaining({
        method: 'POST',
        credentials: 'omit',
        body: JSON.stringify({ cancel_token: 'cancel-token-1234567890', reason: null }),
      }),
    )
  })
})

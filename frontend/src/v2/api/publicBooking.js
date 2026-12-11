import { getBrowserTimezone } from '../constants/enums'
import { v2Request } from './client'

export const getWeeklyAvailability = (publicToken, { start_date, end_date, signal }) =>
  v2Request(`/public/booking-links/${encodeURIComponent(publicToken)}/availability/weekly`, {
    query: { start_date, end_date },
    publicEndpoint: true,
    signal,
  })

export const getMonthlyAvailability = (
  publicToken,
  { year, month, viewer_timezone = getBrowserTimezone(), signal },
) =>
  v2Request(`/public/booking-links/${encodeURIComponent(publicToken)}/availability/monthly`, {
    query: { year, month, viewer_timezone },
    publicEndpoint: true,
    signal,
  })

export const acquireSlotHold = (
  publicToken,
  { start_at, end_at, prospect_timezone = getBrowserTimezone(), idempotency_key },
) =>
  v2Request(`/public/booking-links/${encodeURIComponent(publicToken)}/holds`, {
    method: 'POST',
    body: { start_at, end_at, prospect_timezone, idempotency_key },
    publicEndpoint: true,
  })

export const confirmBooking = (publicToken, bookingId, payload) =>
  v2Request(
    `/public/booking-links/${encodeURIComponent(publicToken)}/bookings/${bookingId}/confirm`,
    {
      method: 'POST',
      body: payload,
      publicEndpoint: true,
    },
  )

export const reschedulePublicBooking = (publicToken, { cancel_token, start_at, end_at }) =>
  v2Request(`/public/booking-links/${encodeURIComponent(publicToken)}/reschedule`, {
    method: 'POST',
    body: { cancel_token, start_at, end_at },
    publicEndpoint: true,
  })

export const cancelPublicBooking = ({ cancel_token, reason }) =>
  v2Request('/public/booking-links/cancel', {
    method: 'POST',
    body: { cancel_token, reason: reason || null },
    publicEndpoint: true,
  })

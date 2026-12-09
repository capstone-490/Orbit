import { getBrowserTimezone } from '../constants/enums'
import { apiRequest } from './client'

export const getWeeklyAvailability = (publicToken, { start_date, end_date, signal } = {}) =>
  apiRequest(`/public/booking-links/${encodeURIComponent(publicToken)}/availability/weekly`, {
    query: { start_date, end_date },
    publicEndpoint: true,
    signal,
  })

export const getMonthlyAvailability = (
  publicToken,
  { year, month, viewer_timezone = getBrowserTimezone(), signal } = {},
) =>
  apiRequest(`/public/booking-links/${encodeURIComponent(publicToken)}/availability/monthly`, {
    query: { year, month, viewer_timezone },
    publicEndpoint: true,
    signal,
  })

export const acquireSlotHold = (
  publicToken,
  { start_at, end_at, prospect_timezone = getBrowserTimezone(), idempotency_key },
) =>
  apiRequest(`/public/booking-links/${encodeURIComponent(publicToken)}/holds`, {
    method: 'POST',
    body: { start_at, end_at, prospect_timezone, idempotency_key },
    publicEndpoint: true,
  })

export const confirmBooking = (publicToken, bookingId, payload) =>
  apiRequest(
    `/public/booking-links/${encodeURIComponent(publicToken)}/bookings/${bookingId}/confirm`,
    {
      method: 'POST',
      body: payload,
      publicEndpoint: true,
    },
  )

export const reschedulePublicBooking = (publicToken, { cancel_token, start_at, end_at }) =>
  apiRequest(`/public/booking-links/${encodeURIComponent(publicToken)}/reschedule`, {
    method: 'POST',
    body: { cancel_token, start_at, end_at },
    publicEndpoint: true,
  })

export const cancelPublicBooking = ({ cancel_token, reason }) =>
  apiRequest('/public/booking-links/cancel', {
    method: 'POST',
    body: { cancel_token, reason: reason || null },
    publicEndpoint: true,
  })

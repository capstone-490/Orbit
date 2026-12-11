import { v2Request } from './client'

export const getMyAdvisorProfile = ({ signal } = {}) => v2Request('/advisors/me', { signal })

export const updateMyAdvisorProfile = (payload) =>
  v2Request('/advisors/me', { method: 'PATCH', body: payload })

export const listMyBookingLinks = ({ signal } = {}) =>
  v2Request('/advisors/me/booking-links', { signal })

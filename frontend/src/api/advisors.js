import { apiRequest } from './client'

export const getMyAdvisorProfile = ({ signal } = {}) => apiRequest('/advisors/me', { signal })

export const updateMyAdvisorProfile = (payload) =>
  apiRequest('/advisors/me', { method: 'PATCH', body: payload })

export const listMyBookingLinks = ({ signal } = {}) =>
  apiRequest('/advisors/me/booking-links', { signal })

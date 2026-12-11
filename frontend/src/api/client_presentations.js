import { apiRequest } from './client'

export const getClientPresentations = (clientId, { signal } = {}) =>
  apiRequest(`/clients/${clientId}/presentations`, { signal })

export const updateClientPresentationStatus = (clientId, presentationSlug, status) =>
  apiRequest(`/clients/${clientId}/presentations/${presentationSlug}`, {
    method: 'PUT',
    body: { status },
  })

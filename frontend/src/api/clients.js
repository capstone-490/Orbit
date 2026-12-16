import { apiRequest } from './client'

export const listClients = ({ limit = 100, offset = 0, signal } = {}) =>
  apiRequest('/clients', { query: { limit, offset }, signal })

export const getClient = (clientId, { signal } = {}) =>
  apiRequest(`/clients/${clientId}`, { signal })

export const createClient = (payload) => apiRequest('/clients', { method: 'POST', body: payload })

export const updateClient = (clientId, payload) =>
  apiRequest(`/clients/${clientId}`, { method: 'PATCH', body: payload })

export const deleteClient = (clientId) => apiRequest(`/clients/${clientId}`, { method: 'DELETE' })

export const getClientTimeline = (clientId, { type = 'all', signal } = {}) =>
  apiRequest(`/clients/${clientId}/timeline`, { query: { type }, signal })

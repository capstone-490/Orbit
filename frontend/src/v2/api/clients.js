import { v2Request } from './client'

export const listClients = ({ limit = 100, offset = 0, signal } = {}) =>
  v2Request('/clients', { query: { limit, offset }, signal })

export const getClient = (clientId, { signal } = {}) =>
  v2Request(`/clients/${clientId}`, { signal })

export const createClient = (payload) => v2Request('/clients', { method: 'POST', body: payload })

export const updateClient = (clientId, payload) =>
  v2Request(`/clients/${clientId}`, { method: 'PATCH', body: payload })

export const deleteClient = (clientId) => v2Request(`/clients/${clientId}`, { method: 'DELETE' })

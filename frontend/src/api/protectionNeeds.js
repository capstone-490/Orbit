import { apiRequest } from './client'

export const listProtectionNeeds = (clientId, { signal } = {}) =>
  apiRequest(`/clients/${clientId}/protection-needs`, { signal })

export const createProtectionNeeds = (clientId, protectionNeeds) =>
  apiRequest(`/clients/${clientId}/protection-needs`, {
    method: 'POST',
    body: { protection_needs: protectionNeeds },
  })

export const updateProtectionNeed = (clientId, needId, payload) =>
  apiRequest(`/clients/${clientId}/protection-needs/${needId}`, {
    method: 'PATCH',
    body: payload,
  })

export const deleteProtectionNeed = (clientId, needId) =>
  apiRequest(`/clients/${clientId}/protection-needs/${needId}`, { method: 'DELETE' })

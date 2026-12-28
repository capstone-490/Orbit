import { apiRequest } from './client'

export const listGoalTypes = ({ signal } = {}) => apiRequest('/goals/types', { signal })

export const listClientGoals = (clientId, { signal } = {}) =>
  apiRequest(`/clients/${clientId}/goals`, { signal })

export const createClientGoals = (clientId, goals) =>
  apiRequest(`/clients/${clientId}/goals`, { method: 'POST', body: { goals } })

export const deleteClientGoal = (clientId, goalId) =>
  apiRequest(`/clients/${clientId}/goals/${goalId}`, { method: 'DELETE' })

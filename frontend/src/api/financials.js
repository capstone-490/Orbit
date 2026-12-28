import { apiRequest } from './client'

export const getFinancialSummary = (clientId, { signal } = {}) =>
  apiRequest(`/clients/${clientId}/financial-summary`, { signal })

export const upsertFinancialSummary = (clientId, payload) =>
  apiRequest(`/clients/${clientId}/financial-summary`, { method: 'PUT', body: payload })

export const listFinancialSnapshots = (clientId, { limit = 50, offset = 0, signal } = {}) =>
  apiRequest(`/clients/${clientId}/financial-snapshots`, { query: { limit, offset }, signal })

export const createFinancialSnapshot = (clientId, payload) =>
  apiRequest(`/clients/${clientId}/financial-snapshots`, { method: 'POST', body: payload })

export async function getLatestFinancialSnapshot(clientId, { signal } = {}) {
  try {
    return await apiRequest(`/clients/${clientId}/financial-snapshots/latest`, { signal })
  } catch (err) {
    if (err.status === 404) return null
    throw err
  }
}

export const getFinancialSnapshot = (clientId, snapshotId, { signal } = {}) =>
  apiRequest(`/clients/${clientId}/financial-snapshots/${snapshotId}`, { signal })

export const replaceFinancialSnapshot = (clientId, snapshotId, payload) =>
  apiRequest(`/clients/${clientId}/financial-snapshots/${snapshotId}`, {
    method: 'PUT',
    body: payload,
  })

export const finalizeFinancialSnapshot = (clientId, snapshotId) =>
  apiRequest(`/clients/${clientId}/financial-snapshots/${snapshotId}/finalize`, { method: 'POST' })

export const deleteFinancialSnapshot = (clientId, snapshotId) =>
  apiRequest(`/clients/${clientId}/financial-snapshots/${snapshotId}`, { method: 'DELETE' })

export const getActionableIssues = (clientId, { snapshot_id, signal } = {}) =>
  apiRequest(`/clients/${clientId}/actionable-issues`, { query: { snapshot_id }, signal })

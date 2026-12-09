import { apiRequest } from './client'

export const listFeatureFlags = ({ signal } = {}) => apiRequest('/feature-flags', { signal })

export const getFeatureFlag = (name, { signal } = {}) =>
  apiRequest(`/feature-flags/${encodeURIComponent(name)}`, { signal })

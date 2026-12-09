import { apiRequest } from './client'

export function registerAdvisor({ display_name, email, password, organization_name, timezone }) {
  const payload = { display_name, email, password, timezone }
  if (organization_name?.trim()) {
    payload.organization_name = organization_name.trim()
  }
  return apiRequest('/auth/register', { method: 'POST', body: payload })
}

export function loginAdvisor({ email, password }) {
  return apiRequest('/auth/login', { method: 'POST', body: { email, password } })
}

export function getCurrentAdvisor({ signal } = {}) {
  return apiRequest('/auth/me', { signal })
}

export function logoutAdvisor() {
  return apiRequest('/auth/logout', { method: 'POST' })
}

export function requestPasswordReset({ email }) {
  return apiRequest('/auth/forgot-password', {
    method: 'POST',
    body: { email },
    publicEndpoint: true,
  })
}

export function validateResetToken(token) {
  return apiRequest('/auth/reset-password/validate', {
    query: { token },
    publicEndpoint: true,
  })
}

export function resetPassword({ token, password }) {
  return apiRequest('/auth/reset-password', {
    method: 'POST',
    body: { token, password },
    publicEndpoint: true,
  })
}

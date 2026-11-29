import { v2Request } from './client'

export function registerAdvisor({ display_name, email, password, organization_name, timezone }) {
  const payload = { display_name, email, password, timezone }
  if (organization_name?.trim()) {
    payload.organization_name = organization_name.trim()
  }
  return v2Request('/auth/register', {
    method: 'POST',
    body: payload,
    skipBridgeRetry: true,
  })
}

export function loginAdvisor({ email, password }) {
  return v2Request('/auth/login', {
    method: 'POST',
    body: { email, password },
    skipBridgeRetry: true,
  })
}

export function getCurrentAdvisor() {
  return v2Request('/auth/me')
}

export function logoutAdvisor() {
  return v2Request('/auth/logout', { method: 'POST', skipBridgeRetry: true })
}

export function requestPasswordReset({ email }) {
  return v2Request('/auth/forgot-password', {
    method: 'POST',
    body: { email },
    publicEndpoint: true,
  })
}

export function validateResetToken(token) {
  return v2Request('/auth/reset-password/validate', {
    query: { token },
    publicEndpoint: true,
  })
}

export function resetPassword({ token, password }) {
  return v2Request('/auth/reset-password', {
    method: 'POST',
    body: { token, password },
    publicEndpoint: true,
  })
}

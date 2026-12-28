const RAW_BASE = (import.meta.env.VITE_API_URL || '/api/v2').replace(/\/$/, '')
export const API_BASE_URL = RAW_BASE

export class ApiError extends Error {
  constructor(message, status, detail = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
  }
}

function buildUrl(path, query) {
  const fullPath = `${API_BASE_URL}${path}`
  if (!query) return fullPath

  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== null && value !== '') {
      params.set(key, String(value))
    }
  }
  const qs = params.toString()
  return qs ? `${fullPath}?${qs}` : fullPath
}

function extractErrorMessage(body, status) {
  if (!body) return `Request failed (${status}).`
  if (typeof body.detail === 'string') return body.detail
  if (Array.isArray(body.detail) && body.detail.length > 0) {
    const first = body.detail[0]
    const field = Array.isArray(first.loc) ? first.loc.slice(1).join('.') : ''
    return field ? `${field}: ${first.msg}` : first.msg
  }
  if (typeof body.message === 'string') return body.message
  return `Request failed (${status}).`
}

export async function apiRequest(
  path,
  { method = 'GET', body, query, signal, publicEndpoint = false } = {},
) {
  const headers = {}
  if (body !== undefined) {
    headers['Content-Type'] = 'application/json'
  }

  const response = await fetch(buildUrl(path, query), {
    method,
    headers,
    signal,
    credentials: publicEndpoint ? 'omit' : 'include',
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })

  if (response.status === 204) return null

  const data = await response.json().catch(() => null)
  if (!response.ok) {
    throw new ApiError(extractErrorMessage(data, response.status), response.status, data?.detail)
  }
  return data
}

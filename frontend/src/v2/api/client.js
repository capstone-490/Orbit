// 50% or more AI-generated code
const API_ORIGIN = import.meta.env.VITE_API_ORIGIN || 'http://127.0.0.1:8001'
export const API_V2_BASE = import.meta.env.VITE_API_V2_URL || `${API_ORIGIN}/api/v2`

export class ApiError extends Error {
  constructor(message, status, detail = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
  }
}

let inFlightBridge = null

export async function attemptSessionBridge() {
  if (!inFlightBridge) {
    inFlightBridge = fetch(`${API_V2_BASE}/auth/bridge`, {
      method: 'POST',
      credentials: 'include',
    })
      .then((res) => res.ok)
      .catch(() => false)
      .finally(() => {
        inFlightBridge = null
      })
  }
  return inFlightBridge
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

/**
 * Unified v2 API client.
 * - Attaches HttpOnly cookies via credentials: 'include' (unless publicEndpoint is true).
 * - On 401 for authenticated endpoints, attempts one silent session bridge from v1 before failing.
 */
export async function v2Request(
  path,
  { method = 'GET', body, query, signal, publicEndpoint = false, skipBridgeRetry = false } = {},
) {
  const url = new URL(`${API_V2_BASE}${path}`)
  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value !== undefined && value !== null && value !== '') {
        url.searchParams.set(key, String(value))
      }
    }
  }

  const headers = {}
  if (body !== undefined) {
    headers['Content-Type'] = 'application/json'
  }

  const doFetch = () =>
    fetch(url.toString(), {
      method,
      headers,
      signal,
      credentials: publicEndpoint ? 'omit' : 'include',
      body: body !== undefined ? JSON.stringify(body) : undefined,
    })

  let response = await doFetch()

  if (
    response.status === 401 &&
    !publicEndpoint &&
    !skipBridgeRetry &&
    !path.startsWith('/auth/login') &&
    !path.startsWith('/auth/register') &&
    !path.startsWith('/auth/bridge')
  ) {
    const bridged = await attemptSessionBridge()
    if (bridged) {
      response = await doFetch()
    }
  }

  if (response.status === 204) return null

  const data = await response.json().catch(() => null)
  if (!response.ok) {
    throw new ApiError(extractErrorMessage(data, response.status), response.status, data?.detail)
  }
  return data
}

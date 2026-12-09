import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { getCurrentAdvisor, loginAdvisor, logoutAdvisor, registerAdvisor } from '../api/auth'
import { API_BASE_URL, ApiError } from '../api/client'

function jsonResponse(body, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: vi.fn().mockResolvedValue(body),
  }
}

describe('Auth API (v2)', () => {
  let fetchMock

  beforeEach(() => {
    fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('registers an advisor with display_name, timezone, and optional organization_name', async () => {
    const session = { identity_id: 'id-1', display_name: 'Jane Doe', email: 'jane@example.com' }
    fetchMock.mockResolvedValue(jsonResponse(session, 201))

    const result = await registerAdvisor({
      display_name: 'Jane Doe',
      email: 'jane@example.com',
      password: 'Password1234!',
      organization_name: '  Maple Wealth  ',
      timezone: 'America/Toronto',
    })

    expect(result).toEqual(session)
    expect(fetchMock).toHaveBeenCalledWith(
      `${API_BASE_URL}/auth/register`,
      expect.objectContaining({
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          display_name: 'Jane Doe',
          email: 'jane@example.com',
          password: 'Password1234!',
          timezone: 'America/Toronto',
          organization_name: 'Maple Wealth',
        }),
      }),
    )
  })

  it('omits organization_name when blank', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ identity_id: 'id-1' }, 201))

    await registerAdvisor({
      display_name: 'Jane Doe',
      email: 'jane@example.com',
      password: 'Password1234!',
      organization_name: '   ',
      timezone: 'America/Toronto',
    })

    const sentBody = JSON.parse(fetchMock.mock.calls[0][1].body)
    expect(sentBody).not.toHaveProperty('organization_name')
  })

  it('logs in an advisor and sends credentials cookie', async () => {
    const payload = { expires_in: 3600, advisor: { identity_id: 'id-1', email: 'a@b.com' } }
    fetchMock.mockResolvedValue(jsonResponse(payload))

    const result = await loginAdvisor({ email: 'a@b.com', password: 'secret' })

    expect(result).toEqual(payload)
    expect(fetchMock).toHaveBeenCalledWith(
      `${API_BASE_URL}/auth/login`,
      expect.objectContaining({
        method: 'POST',
        credentials: 'include',
        body: JSON.stringify({ email: 'a@b.com', password: 'secret' }),
      }),
    )
  })

  it('fetches the current advisor session', async () => {
    const session = { identity_id: 'id-1', display_name: 'Advisor' }
    fetchMock.mockResolvedValue(jsonResponse(session))

    await expect(getCurrentAdvisor()).resolves.toEqual(session)
    expect(fetchMock).toHaveBeenCalledWith(
      `${API_BASE_URL}/auth/me`,
      expect.objectContaining({ method: 'GET', credentials: 'include' }),
    )
  })

  it('logs out the current advisor', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ message: 'Signed out.' }))

    await expect(logoutAdvisor()).resolves.toEqual({ message: 'Signed out.' })
    expect(fetchMock).toHaveBeenCalledWith(
      `${API_BASE_URL}/auth/logout`,
      expect.objectContaining({ method: 'POST', credentials: 'include' }),
    )
  })

  it('throws ApiError with string detail or validation detail array', async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ detail: 'Invalid email or password.' }, 401))

    await expect(loginAdvisor({ email: 'a@b.com', password: 'bad' })).rejects.toMatchObject({
      name: 'ApiError',
      status: 401,
      message: 'Invalid email or password.',
    })

    fetchMock.mockResolvedValueOnce(
      jsonResponse({ detail: [{ loc: ['body', 'password'], msg: 'too short' }] }, 422),
    )

    try {
      await registerAdvisor({
        display_name: 'Jane',
        email: 'a@b.com',
        password: 'short',
        timezone: 'America/Toronto',
      })
      expect.fail('Expected ApiError')
    } catch (err) {
      expect(err).toBeInstanceOf(ApiError)
      expect(err.status).toBe(422)
      expect(err.message).toBe('password: too short')
    }
  })
})

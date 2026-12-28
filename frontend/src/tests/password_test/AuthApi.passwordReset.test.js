import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { requestPasswordReset, resetPassword, validateResetToken } from '../../api/auth'
import { API_BASE_URL } from '../../api/client'

function jsonResponse(body, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: vi.fn().mockResolvedValue(body),
  }
}

describe('Password reset API (v2)', () => {
  let fetchMock

  beforeEach(() => {
    fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('requests a password reset without sending cookies', async () => {
    const body = {
      message: 'If an account exists for that email, a password reset link has been sent.',
    }
    fetchMock.mockResolvedValue(jsonResponse(body))

    const result = await requestPasswordReset({ email: 'advisor@example.com' })

    expect(result).toEqual(body)
    expect(fetchMock).toHaveBeenCalledWith(
      `${API_BASE_URL}/auth/forgot-password`,
      expect.objectContaining({
        method: 'POST',
        credentials: 'omit',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: 'advisor@example.com' }),
      }),
    )
  })

  it('validates a reset token via query string', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ message: 'Token is valid.' }))

    const result = await validateResetToken('tok_12345678901234567890')

    expect(result).toEqual({ message: 'Token is valid.' })
    expect(fetchMock).toHaveBeenCalledWith(
      `${API_BASE_URL}/auth/reset-password/validate?token=tok_12345678901234567890`,
      expect.objectContaining({ method: 'GET', credentials: 'omit' }),
    )
  })

  it('submits the new password with token', async () => {
    const body = { message: 'Your password has been reset. You can now sign in.' }
    fetchMock.mockResolvedValue(jsonResponse(body))

    const result = await resetPassword({
      token: 'tok_12345678901234567890',
      password: 'NewStrongPassword123!',
    })

    expect(result).toEqual(body)
    expect(fetchMock).toHaveBeenCalledWith(
      `${API_BASE_URL}/auth/reset-password`,
      expect.objectContaining({
        method: 'POST',
        credentials: 'omit',
        body: JSON.stringify({
          token: 'tok_12345678901234567890',
          password: 'NewStrongPassword123!',
        }),
      }),
    )
  })

  it('surfaces backend error message for expired reset tokens', async () => {
    fetchMock.mockResolvedValue(
      jsonResponse({ detail: 'This reset link is invalid or has expired.' }, 400),
    )

    await expect(validateResetToken('expired-token-1234567890')).rejects.toMatchObject({
      status: 400,
      message: 'This reset link is invalid or has expired.',
    })
  })
})

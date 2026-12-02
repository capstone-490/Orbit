import { afterEach, describe, expect, it, vi } from 'vitest'
import { getActionableIssues } from '../services/ActionableIssuesApi'
import { API_BASE_URL } from '../services/AuthApi'

vi.mock('../services/AuthApi', () => ({
  API_BASE_URL: 'http://localhost:8001/api/v1',
  withAuthCredentials: (options = {}) => ({
    credentials: 'include',
    ...options,
  }),
}))

describe('ActionableIssuesApi', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    vi.clearAllMocks()
  })

  it('retrieves actionable issues for a client', async () => {
    const issues = [
      {
        type: 'cash_flow',
        title: 'Positive Monthly Cash Flow',
        status: 'healthy',
        monthly_cash_flow: 4300,
      },
    ]

    const mockFetch = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => issues,
    })

    vi.stubGlobal('fetch', mockFetch)

    const result = await getActionableIssues(1)

    expect(mockFetch).toHaveBeenCalledWith(
      `${API_BASE_URL}/clients/1/actionable-issues`,
      expect.objectContaining({
        credentials: 'include',
      }),
    )

    expect(result).toEqual(issues)
  })

  it('returns an empty list when no flags are available', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => [],
      }),
    )

    await expect(getActionableIssues(1)).resolves.toEqual([])
  })

  it('returns the backend error message', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: false,
        json: async () => ({
          detail: 'Client not found',
        }),
      }),
    )

    await expect(getActionableIssues(1)).rejects.toThrow('Client not found')
  })

  it('uses the fallback error message when the response cannot be parsed', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: false,
        json: async () => {
          throw new Error('Invalid JSON')
        },
      }),
    )

    await expect(getActionableIssues(1)).rejects.toThrow('Unable to load actionable issues.')
  })

  it('handles network errors', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('Network unavailable')))

    await expect(getActionableIssues(1)).rejects.toThrow('Network unavailable')
  })
})

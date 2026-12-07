// 50% or more AI-generated code

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { API_BASE_URL } from '../services/AuthApi'
import {
  getClientPresentations,
  updateClientPresentationStatus,
} from '../services/ClientPresentationsApi'

describe('ClientPresentationsApi', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('loads the shared presentations and client statuses with credentials', async () => {
    fetch.mockResolvedValue({ ok: true, json: async () => [] })

    await expect(getClientPresentations(4)).resolves.toEqual([])

    expect(fetch).toHaveBeenCalledWith(`${API_BASE_URL}/clients/4/presentations`, {
      credentials: 'include',
    })
  })

  it('updates one presentation status with credentials', async () => {
    fetch.mockResolvedValue({
      ok: true,
      json: async () => ({
        status: 'completed',
        completed_at: '2026-11-29T21:45:00+00:00',
      }),
    })

    await updateClientPresentationStatus(4, 'fc2-tax', 'completed')

    expect(fetch).toHaveBeenCalledWith(`${API_BASE_URL}/clients/4/presentations/fc2-tax`, {
      method: 'PUT',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ status: 'completed' }),
    })
  })

  it('surfaces API errors', async () => {
    fetch.mockResolvedValue({ ok: false })

    await expect(getClientPresentations(4)).rejects.toThrow('Unable to load client presentations.')
    await expect(updateClientPresentationStatus(4, 'fc2-tax', 'completed')).rejects.toThrow(
      'Unable to update presentation status.',
    )
  })
})

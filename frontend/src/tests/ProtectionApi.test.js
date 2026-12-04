// AI assistance used; to identify frontend test scenarios, develop test assertions, tests were reviewed and validated locally
// 50% or more AI-generated
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { API_BASE_URL } from '../services/AuthApi'
import {
  createProtectionNeeds,
  deleteProtectionNeed,
  getProtectionNeeds,
  updateProtectionNeed,
} from '../services/ProtectionApi'

vi.mock('../services/AuthApi', () => ({
  API_BASE_URL: 'http://localhost:8001/api/v1',
  withAuthCredentials: vi.fn((options = {}) => options),
}))

const PROTECTION_NEEDS = [
  {
    id: 1,
    type: 'Emergency Fund',
    amount: 15000,
    secured: false,
  },
]

const PROTECTION_PAYLOAD = [
  {
    type: 'Emergency Fund',
    amount: 15000,
    secured: false,
  },
]

const PROTECTION_URL = `${API_BASE_URL}/clients/1/protection-needs`

describe('ProtectionApi', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.clearAllMocks()
  })

  it('fetches client protection needs', async () => {
    fetch.mockResolvedValue({
      ok: true,
      json: async () => PROTECTION_NEEDS,
    })

    const result = await getProtectionNeeds(1)

    expect(fetch).toHaveBeenCalledWith(PROTECTION_URL, {})

    expect(result).toEqual(PROTECTION_NEEDS)
  })

  it('sends a POST request to create protection needs', async () => {
    fetch.mockResolvedValue({
      ok: true,
      json: async () => ({
        protection_needs: PROTECTION_NEEDS,
      }),
    })

    const result = await createProtectionNeeds(1, PROTECTION_PAYLOAD)

    expect(fetch).toHaveBeenCalledWith(PROTECTION_URL, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        protection_needs: PROTECTION_PAYLOAD,
      }),
    })

    expect(result.protection_needs).toEqual(PROTECTION_NEEDS)
  })

  it('sends a PUT request to update a protection need', async () => {
    const updatedProtection = {
      type: 'Emergency Fund',
      amount: 30000,
      secured: true,
    }

    fetch.mockResolvedValue({
      ok: true,
      json: async () => ({
        protection_need: {
          id: 1,
          ...updatedProtection,
        },
      }),
    })

    const result = await updateProtectionNeed(1, 1, updatedProtection)

    expect(fetch).toHaveBeenCalledWith(`${PROTECTION_URL}/1`, {
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(updatedProtection),
    })

    expect(result.protection_need).toEqual({
      id: 1,
      ...updatedProtection,
    })
  })

  it('sends a DELETE request to remove a protection need', async () => {
    fetch.mockResolvedValue({
      ok: true,
      json: async () => ({
        message: 'Protection need deleted successfully',
      }),
    })

    await deleteProtectionNeed(1, 1)

    expect(fetch).toHaveBeenCalledWith(`${PROTECTION_URL}/1`, {
      method: 'DELETE',
    })
  })

  it('throws an error when the backend request fails', async () => {
    fetch.mockResolvedValue({
      ok: false,
      json: async () => ({
        detail: 'Client not found',
      }),
    })

    await expect(getProtectionNeeds(1)).rejects.toThrow('Client not found')
  })
})

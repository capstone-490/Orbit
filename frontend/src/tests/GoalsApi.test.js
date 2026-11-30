// AI assistance used; to identify frontend test scenarios, develop test assertions, tests were reviewed and validated locally
// 50% or more AI-generated
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import {
  getGoalTypes,
  getClientGoals,
  createClientGoals,
  deleteClientGoal,
} from '../services/GoalsApi'
import { API_BASE_URL } from '../services/AuthApi'

vi.mock('../services/AuthApi', () => ({
  API_BASE_URL: 'http://localhost:8001/api/v1',
  withAuthCredentials: vi.fn((options = {}) => options),
}))

const GOALS = [
  {
    duration: 'Short-term',
    type: 'emergency_fund',
  },
]

describe('GoalsApi', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.clearAllMocks()
  })

  it('fetches predefined goal types', async () => {
    const data = [
      {
        code: 'emergency_fund',
        name: 'Emergency Fund',
        duration: 'Short-term',
        category: 'Cash Reserve',
      },
    ]

    fetch.mockResolvedValue({
      ok: true,
      json: async () => data,
    })

    const result = await getGoalTypes()

    expect(fetch).toHaveBeenCalledWith(
      `${API_BASE_URL}/goals/types`,
      {},
    )

    expect(result).toEqual(data)
  })

  it('fetches client financial goals', async () => {
    fetch.mockResolvedValue({
      ok: true,
      json: async () => GOALS,
    })

    const result = await getClientGoals(1)

    expect(fetch).toHaveBeenCalledWith(
      `${API_BASE_URL}/clients/1/goals`,
      {},
    )

    expect(result).toEqual(GOALS)
  })

  it('sends a POST request to create goals', async () => {
    fetch.mockResolvedValue({
      ok: true,
      json: async () => ({ goals: GOALS }),
    })

    await createClientGoals(1, GOALS)

    expect(fetch).toHaveBeenCalledWith(
      `${API_BASE_URL}/clients/1/goals`,
      {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ goals: GOALS }),
      },
    )
  })

  it('sends a DELETE request to remove a goal', async () => {
    fetch.mockResolvedValue({
      ok: true,
      json: async () => ({
        message: 'Financial goal deleted successfully',
      }),
    })

    await deleteClientGoal(1, 2)

    expect(fetch).toHaveBeenCalledWith(
      `${API_BASE_URL}/clients/1/goals/2`,
      {
        method: 'DELETE',
      },
    )
  })

  it('throws an error when the backend request fails', async () => {
    fetch.mockResolvedValue({
      ok: false,
      json: async () => ({
        detail: 'Client not found',
      }),
    })

    await expect(getClientGoals(1)).rejects.toThrow(
      'Client not found',
    )
  })
})
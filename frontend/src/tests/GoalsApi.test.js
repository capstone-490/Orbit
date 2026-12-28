// AI assistance used; to identify frontend test scenarios, develop test assertions, tests were reviewed and validated locally
// 50% or more AI-generated
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { API_BASE_URL } from '../api/client'
import { createClientGoals, deleteClientGoal, listClientGoals, listGoalTypes } from '../api/goals'

function jsonResponse(body, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: vi.fn().mockResolvedValue(body),
  }
}

const CLIENT_ID = '0195a1b2-c3d4-7e5f-8a9b-0c1d2e3f4a5b'
const GOAL_ID = '0195a1b2-c3d4-7e5f-8a9b-111111111111'

describe('Goals API (v2)', () => {
  let fetchMock

  beforeEach(() => {
    fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('lists goal types', async () => {
    const types = [{ code: 'retirement', name: 'Build Retirement Wealth', duration: 'long_term' }]
    fetchMock.mockResolvedValue(jsonResponse(types))

    await expect(listGoalTypes()).resolves.toEqual(types)
    expect(fetchMock).toHaveBeenCalledWith(
      `${API_BASE_URL}/goals/types`,
      expect.objectContaining({ method: 'GET', credentials: 'include' }),
    )
  })

  it('lists goals for a client', async () => {
    const goals = [
      { id: GOAL_ID, name: 'Retirement', duration: 'long_term', goal_type: 'retirement' },
    ]
    fetchMock.mockResolvedValue(jsonResponse(goals))

    await expect(listClientGoals(CLIENT_ID)).resolves.toEqual(goals)
    expect(fetchMock).toHaveBeenCalledWith(
      `${API_BASE_URL}/clients/${CLIENT_ID}/goals`,
      expect.objectContaining({ method: 'GET', credentials: 'include' }),
    )
  })

  it('creates goals wrapped in { goals } payload', async () => {
    const items = [{ duration: 'short_term', goal_type: 'emergency_fund' }]
    fetchMock.mockResolvedValue(jsonResponse([{ id: GOAL_ID, ...items[0] }], 201))

    await createClientGoals(CLIENT_ID, items)

    expect(fetchMock).toHaveBeenCalledWith(
      `${API_BASE_URL}/clients/${CLIENT_ID}/goals`,
      expect.objectContaining({
        method: 'POST',
        credentials: 'include',
        body: JSON.stringify({ goals: items }),
      }),
    )
  })

  it('deletes a goal and handles 204 No Content', async () => {
    fetchMock.mockResolvedValue({ ok: true, status: 204, json: vi.fn() })

    await expect(deleteClientGoal(CLIENT_ID, GOAL_ID)).resolves.toBeNull()
    expect(fetchMock).toHaveBeenCalledWith(
      `${API_BASE_URL}/clients/${CLIENT_ID}/goals/${GOAL_ID}`,
      expect.objectContaining({ method: 'DELETE', credentials: 'include' }),
    )
  })
})

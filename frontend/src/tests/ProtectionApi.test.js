// AI assistance used; to identify frontend test scenarios, develop test assertions, tests were reviewed and validated locally
// 50% or more AI-generated
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { API_BASE_URL } from '../api/client'
import {
  createProtectionNeeds,
  deleteProtectionNeed,
  listProtectionNeeds,
  updateProtectionNeed,
} from '../api/protectionNeeds'

function jsonResponse(body, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: vi.fn().mockResolvedValue(body),
  }
}

const CLIENT_ID = '0195a1b2-c3d4-7e5f-8a9b-0c1d2e3f4a5b'
const NEED_ID = '0195a1b2-c3d4-7e5f-8a9b-333333333333'

describe('Protection Needs API (v2)', () => {
  let fetchMock

  beforeEach(() => {
    fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('lists protection needs for a client', async () => {
    const needs = [
      { id: NEED_ID, need_type: 'debt_repayment', amount: '50000.00', is_secured: true },
    ]
    fetchMock.mockResolvedValue(jsonResponse(needs))

    await expect(listProtectionNeeds(CLIENT_ID)).resolves.toEqual(needs)
    expect(fetchMock).toHaveBeenCalledWith(
      `${API_BASE_URL}/clients/${CLIENT_ID}/protection-needs`,
      expect.objectContaining({ method: 'GET', credentials: 'include' }),
    )
  })

  it('creates protection needs wrapped in { protection_needs } payload', async () => {
    const items = [{ need_type: 'income_replacement', amount: 100000, is_secured: false }]
    fetchMock.mockResolvedValue(jsonResponse([{ id: NEED_ID, ...items[0] }], 201))

    await createProtectionNeeds(CLIENT_ID, items)

    expect(fetchMock).toHaveBeenCalledWith(
      `${API_BASE_URL}/clients/${CLIENT_ID}/protection-needs`,
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({ protection_needs: items }),
      }),
    )
  })

  it('updates a protection need via PATCH', async () => {
    const updated = {
      id: NEED_ID,
      need_type: 'debt_repayment',
      amount: '25000.00',
      is_secured: true,
    }
    fetchMock.mockResolvedValue(jsonResponse(updated))

    await expect(
      updateProtectionNeed(CLIENT_ID, NEED_ID, { amount: 25000, is_secured: true }),
    ).resolves.toEqual(updated)
    expect(fetchMock).toHaveBeenCalledWith(
      `${API_BASE_URL}/clients/${CLIENT_ID}/protection-needs/${NEED_ID}`,
      expect.objectContaining({
        method: 'PATCH',
        body: JSON.stringify({ amount: 25000, is_secured: true }),
      }),
    )
  })

  it('deletes a protection need and returns null on 204', async () => {
    fetchMock.mockResolvedValue({ ok: true, status: 204, json: vi.fn() })

    await expect(deleteProtectionNeed(CLIENT_ID, NEED_ID)).resolves.toBeNull()
    expect(fetchMock).toHaveBeenCalledWith(
      `${API_BASE_URL}/clients/${CLIENT_ID}/protection-needs/${NEED_ID}`,
      expect.objectContaining({ method: 'DELETE' }),
    )
  })
})

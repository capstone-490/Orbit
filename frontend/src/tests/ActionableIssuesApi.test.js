import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { API_BASE_URL } from '../api/client'
import {
  createFinancialSnapshot,
  finalizeFinancialSnapshot,
  getActionableIssues,
  getFinancialSummary,
  getLatestFinancialSnapshot,
  replaceFinancialSnapshot,
  upsertFinancialSummary,
} from '../api/financials'

function jsonResponse(body, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: vi.fn().mockResolvedValue(body),
  }
}

const CLIENT_ID = '0195a1b2-c3d4-7e5f-8a9b-0c1d2e3f4a5b'
const SNAPSHOT_ID = '0195a1b2-c3d4-7e5f-8a9b-999999999999'

describe('Financials & Actionable Issues API (v2)', () => {
  let fetchMock

  beforeEach(() => {
    fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('fetches actionable issues for a client', async () => {
    const issues = [{ type: 'cash_flow', status: 'healthy', title: 'Positive Monthly Cash Flow' }]
    fetchMock.mockResolvedValue(jsonResponse(issues))

    await expect(getActionableIssues(CLIENT_ID)).resolves.toEqual(issues)
    expect(fetchMock).toHaveBeenCalledWith(
      `${API_BASE_URL}/clients/${CLIENT_ID}/actionable-issues`,
      expect.objectContaining({ method: 'GET', credentials: 'include' }),
    )
  })

  it('passes optional snapshot_id when fetching actionable issues', async () => {
    fetchMock.mockResolvedValue(jsonResponse([]))

    await getActionableIssues(CLIENT_ID, { snapshot_id: SNAPSHOT_ID })

    expect(fetchMock).toHaveBeenCalledWith(
      `${API_BASE_URL}/clients/${CLIENT_ID}/actionable-issues?snapshot_id=${SNAPSHOT_ID}`,
      expect.objectContaining({ method: 'GET', credentials: 'include' }),
    )
  })

  it('returns null when latest financial snapshot responds with 404', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ detail: 'Not found' }, 404))

    await expect(getLatestFinancialSnapshot(CLIENT_ID)).resolves.toBeNull()
  })

  it('rethrows non-404 errors from getLatestFinancialSnapshot', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ detail: 'Server error' }, 500))

    await expect(getLatestFinancialSnapshot(CLIENT_ID)).rejects.toMatchObject({
      status: 500,
      message: 'Server error',
    })
  })

  it('creates, replaces, and finalizes financial snapshots and upserts summary', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ id: SNAPSHOT_ID }, 201))
    await createFinancialSnapshot(CLIENT_ID, { clone_from_latest: true })
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/clients/${CLIENT_ID}/financial-snapshots`,
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({ clone_from_latest: true }),
      }),
    )

    fetchMock.mockResolvedValue(jsonResponse({ id: SNAPSHOT_ID }))
    await replaceFinancialSnapshot(CLIENT_ID, SNAPSHOT_ID, {
      expenses: [],
      incomes: [],
      assets: [],
      debts: [],
    })
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/clients/${CLIENT_ID}/financial-snapshots/${SNAPSHOT_ID}`,
      expect.objectContaining({ method: 'PUT' }),
    )

    await finalizeFinancialSnapshot(CLIENT_ID, SNAPSHOT_ID)
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/clients/${CLIENT_ID}/financial-snapshots/${SNAPSHOT_ID}/finalize`,
      expect.objectContaining({ method: 'POST' }),
    )

    await getFinancialSummary(CLIENT_ID)
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/clients/${CLIENT_ID}/financial-summary`,
      expect.objectContaining({ method: 'GET' }),
    )

    await upsertFinancialSummary(CLIENT_ID, { annual_income: 120000, risk_tolerance: 'moderate' })
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/clients/${CLIENT_ID}/financial-summary`,
      expect.objectContaining({
        method: 'PUT',
        body: JSON.stringify({ annual_income: 120000, risk_tolerance: 'moderate' }),
      }),
    )
  })
})

import { describe, expect, it } from 'vitest'
import {
  calculateSnapshotTotals,
  formatSnapshotAmount,
} from '../components/client_profile/snapshotTotals'

describe('snapshot preview calculations', () => {
  it('converts and aggregates frequencies before rounding revenue', () => {
    const result = calculateSnapshotTotals(
      [
        { amount: '10', frequency: 'weekly' },
        { amount: '100', frequency: 'monthly' },
        { amount: '520', frequency: 'annually' },
      ],
      [{ amount: '100', frequency: 'weekly' }],
      [{ value: '500' }],
      [{ balance: '50' }],
    )
    expect(result.expenses).toEqual({
      weekly_total: 4308n,
      monthly_total: 18667n,
      annual_total: 224000n,
    })
    expect(result.revenue).toEqual({
      weekly_total: 5692n,
      monthly_total: 24667n,
      annual_total: 296000n,
    })
    expect(result.net_worth).toBe(45000n)
  })

  it('rounds ties to even, including negative values', () => {
    const result = calculateSnapshotTotals(
      [{ amount: '0.06', frequency: 'annually' }],
      [{ amount: '0.18', frequency: 'annually' }],
      [],
      [],
    )
    expect(result.expenses.monthly_total).toBe(0n)
    expect(result.income.monthly_total).toBe(2n)
    expect(result.revenue.monthly_total).toBe(1n)
    expect(
      calculateSnapshotTotals([{ amount: '0.18', frequency: 'annually' }], [], [], []).revenue
        .monthly_total,
    ).toBe(-2n)
  })

  it('ignores invalid and nonpositive values and preserves large exact cents', () => {
    const result = calculateSnapshotTotals(
      [],
      [
        { amount: '', frequency: 'weekly' },
        { amount: '-1', frequency: 'weekly' },
        { amount: '1.234', frequency: 'weekly' },
        { amount: '999999999999.99', frequency: 'weekly' },
      ],
      [{ value: '999999999999.99' }, { value: '999999999999.99' }],
      [{ balance: '0' }],
    )
    expect(result.income.annual_total).toBe(5199999999999948n)
    expect(result.assets.total).toBe(199999999999998n)
    expect(formatSnapshotAmount(-101n)).toBe('-1.01')
  })

  it('accepts a leading-decimal value and rounds aggregate values rather than each row', () => {
    const result = calculateSnapshotTotals(
      [],
      [
        { amount: '.50', frequency: 'annually' },
        { amount: '0.50', frequency: 'annually' },
      ],
      [],
      [],
    )
    expect(result.income.monthly_total).toBe(8n)
    expect(result.income.annual_total).toBe(100n)
  })
})

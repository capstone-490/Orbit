function positiveCents(value) {
  const match = /^(?:(\d{1,12})(?:\.(\d{0,2}))?|\.(\d{1,2}))$/.exec(value.trim())
  if (!match) return 0n
  const cents = BigInt(match[1] || '0') * 100n + BigInt((match[2] || match[3] || '').padEnd(2, '0'))
  return cents > 0n ? cents : 0n
}

function roundedDivide(value, divisor) {
  const sign = value < 0n ? -1n : 1n
  const absolute = value < 0n ? -value : value
  const quotient = absolute / divisor
  const remainder = absolute % divisor
  const increment = remainder * 2n > divisor || (remainder * 2n === divisor && quotient % 2n === 1n)
  return sign * (quotient + (increment ? 1n : 0n))
}

function annualCents(items) {
  const multipliers = { weekly: 52n, monthly: 12n, annually: 1n }
  return items.reduce(
    (sum, item) => sum + positiveCents(item.amount) * (multipliers[item.frequency] ?? 0n),
    0n,
  )
}

function periodTotals(annual) {
  return {
    weekly_total: roundedDivide(annual, 52n),
    monthly_total: roundedDivide(annual, 12n),
    annual_total: annual,
  }
}

/**
 * @param {{ amount: string, frequency: string }[]} expenses
 * @param {{ amount: string, frequency: string }[]} income
 * @param {{ value: string }[]} assets
 * @param {{ balance: string }[]} debts
 */
export function calculateSnapshotTotals(expenses, income, assets, debts) {
  const annualExpenses = annualCents(expenses)
  const annualIncome = annualCents(income)
  const totalAssets = assets.reduce((sum, item) => sum + positiveCents(item.value), 0n)
  const totalDebts = debts.reduce((sum, item) => sum + positiveCents(item.balance), 0n)
  return {
    expenses: periodTotals(annualExpenses),
    income: periodTotals(annualIncome),
    revenue: periodTotals(annualIncome - annualExpenses),
    assets: { total: totalAssets },
    debts: { total: totalDebts },
    net_worth: totalAssets - totalDebts,
  }
}

export function formatSnapshotAmount(cents) {
  const absolute = cents < 0n ? -cents : cents
  const separator = new Intl.NumberFormat()
    .formatToParts(1.1)
    .find((part) => part.type === 'decimal').value
  return `${cents < 0n ? '-' : ''}${(absolute / 100n).toLocaleString()}${separator}${String(
    absolute % 100n,
  ).padStart(2, '0')}`
}

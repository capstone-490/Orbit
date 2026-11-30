// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import '@testing-library/jest-dom/vitest'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import ClientSnapshot from '../components/client_profile/ClientSnapshot'
import { API_BASE_URL } from '../services/AuthApi'

const emptySnapshot = {
  expenses: [],
  income: [],
  assets: [],
  debts: [],
  totals: {
    expenses: { weekly_total: 0, monthly_total: 0, annual_total: 0 },
    income: { weekly_total: 0, monthly_total: 0, annual_total: 0 },
    revenue: { weekly_total: 0, monthly_total: 0, annual_total: 0 },
    assets: { total: 0 },
    debts: { total: 0 },
    net_worth: 0,
  },
}

const response = (body, ok = true) => ({
  ok,
  json: vi.fn().mockResolvedValue(body),
})

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn())
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

async function renderSnapshot(snapshot = emptySnapshot) {
  fetch.mockResolvedValueOnce(response(snapshot))
  render(<ClientSnapshot client={{ id: 1 }} />)
  await screen.findByRole('button', { name: 'Save snapshot' })
}

describe('financial snapshot', () => {
  it.each([
    ['income', 'Income description', 'Income amount'],
    ['expense', 'Expense description', 'Expense amount'],
    ['asset', 'Asset description', 'Asset value'],
    ['debt', 'Debt description', 'Debt balance'],
  ])('edits and removes new %s rows independently', async (kind, description, amount) => {
    await renderSnapshot()
    fireEvent.click(screen.getByRole('button', { name: `Add ${kind}` }))
    fireEvent.click(screen.getByRole('button', { name: `Add ${kind}` }))

    const descriptions = screen.getAllByLabelText(description)
    fireEvent.change(descriptions[0], { target: { value: 'First' } })
    fireEvent.change(descriptions[1], { target: { value: 'Second' } })
    fireEvent.change(screen.getAllByLabelText(amount)[0], { target: { value: '42' } })
    expect(screen.getAllByLabelText(description)[0]).toHaveValue('First')
    expect(screen.getAllByLabelText(description)[1]).toHaveValue('Second')
    expect(screen.getAllByLabelText(amount)[1]).toHaveValue(null)

    fireEvent.click(screen.getByRole('button', { name: 'Remove First' }))
    expect(screen.getAllByLabelText(description)).toHaveLength(1)
    expect(screen.getByLabelText(description)).toHaveValue('Second')
  })

  it.each([
    ['income', 'Each income item needs'],
    ['expense', 'Each expense needs'],
    ['asset', 'Each asset needs'],
    ['debt', 'Each debt needs'],
  ])('rejects invalid %s before saving', async (kind, message) => {
    await renderSnapshot()
    fireEvent.click(screen.getByRole('button', { name: `Add ${kind}` }))
    fireEvent.click(screen.getByRole('button', { name: 'Save snapshot' }))
    expect(screen.getByRole('alert')).toHaveTextContent(message)
    expect(fetch).toHaveBeenCalledTimes(1)
  })

  it('saves all categories and displays the returned snapshot', async () => {
    await renderSnapshot()
    const saved = {
      ...emptySnapshot,
      income: [{ id: 1, description: 'Salary', amount: '100', frequency: 'weekly' }],
      expenses: [{ id: 2, description: 'Rent', amount: '10', frequency: 'annually' }],
      assets: [{ id: 3, description: 'House', value: '500' }],
      debts: [{ id: 4, description: 'Loan', balance: '50', interest_rate: '2' }],
    }
    fetch.mockResolvedValueOnce(response(saved))

    for (const [kind, label, name, amount, value] of [
      ['income', 'Income description', 'Salary', 'Income amount', '100'],
      ['expense', 'Expense description', 'Rent', 'Expense amount', '10'],
      ['asset', 'Asset description', 'House', 'Asset value', '500'],
      ['debt', 'Debt description', 'Loan', 'Debt balance', '50'],
    ]) {
      fireEvent.click(screen.getByRole('button', { name: `Add ${kind}` }))
      fireEvent.change(screen.getByLabelText(label), { target: { value: ` ${name} ` } })
      fireEvent.change(screen.getByLabelText(amount), { target: { value } })
    }
    fireEvent.change(screen.getByLabelText('Income frequency'), { target: { value: 'weekly' } })
    fireEvent.change(screen.getByLabelText('Expense frequency'), { target: { value: 'annually' } })
    fireEvent.change(screen.getByLabelText('Interest rate'), { target: { value: '2' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save snapshot' }))
    expect(await screen.findByText('Financial snapshot saved.')).toBeInTheDocument()
    expect(fetch).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/clients/1/financial-snapshot`,
      expect.objectContaining({
        method: 'PUT',
        body: JSON.stringify({
          expenses: [{ description: 'Rent', amount: 10, frequency: 'annually' }],
          income: [{ description: 'Salary', amount: 100, frequency: 'weekly' }],
          assets: [{ description: 'House', value: 500 }],
          debts: [{ description: 'Loan', balance: 50, interest_rate: 2 }],
        }),
      }),
    )
    expect(screen.getByLabelText('Income description')).toHaveValue('Salary')
    expect(screen.getByLabelText('Debt balance')).toHaveValue(50)
    expect(within(screen.getByRole('group', { name: 'Assets' })).getByText('Total')).toBeVisible()
  })

  it('shows load and save errors', async () => {
    fetch.mockResolvedValueOnce(response({}, false))
    const rendered = render(<ClientSnapshot client={{ id: 1 }} />)
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Unable to load the financial snapshot.',
    )
    rendered.unmount()

    await renderSnapshot()
    fetch.mockResolvedValueOnce(response({ detail: 'Cannot save' }, false))
    fireEvent.click(screen.getByRole('button', { name: 'Save snapshot' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Cannot save')
  })
})

// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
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

function deferred() {
  let resolve
  let reject
  const promise = new Promise((resolvePromise, rejectPromise) => {
    resolve = resolvePromise
    reject = rejectPromise
  })
  return { promise, resolve, reject }
}

const withIncome = (description) => ({
  ...emptySnapshot,
  income: [{ id: 1, description, amount: '100', frequency: 'weekly' }],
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
  it('exposes an accessible named financial snapshot region', async () => {
    await renderSnapshot()
    expect(screen.getByRole('region', { name: 'Financial snapshot' })).toBeVisible()
  })

  it('updates preview totals for edits, frequency changes, invalid values and removals', async () => {
    await renderSnapshot()
    fireEvent.click(screen.getByRole('button', { name: 'Add income' }))
    fireEvent.change(screen.getByLabelText('Income amount'), { target: { value: '100' } })
    fireEvent.change(screen.getByLabelText('Income frequency'), { target: { value: 'weekly' } })
    const income = within(screen.getByRole('group', { name: 'Income Source' }))
    const revenue = within(screen.getByRole('group', { name: 'Revenue calculation' }))
    expect(income.getByText('5,200.00')).toBeVisible()
    expect(revenue.getByText('433.33')).toBeVisible()

    fireEvent.change(screen.getByLabelText('Income frequency'), { target: { value: 'monthly' } })
    expect(income.getByText('1,200.00')).toBeVisible()
    fireEvent.click(screen.getByRole('button', { name: 'Add expense' }))
    fireEvent.change(screen.getByLabelText('Expense amount'), { target: { value: '150' } })
    expect(revenue.getByText('-50.00')).toBeVisible()

    fireEvent.click(screen.getByRole('button', { name: 'Add asset' }))
    fireEvent.change(screen.getByLabelText('Asset value'), { target: { value: '500.50' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add debt' }))
    fireEvent.change(screen.getByLabelText('Debt balance'), { target: { value: '100.25' } })
    const netWorth = within(screen.getByRole('group', { name: 'Net worth calculation' }))
    expect(netWorth.getByText('400.25')).toBeVisible()
    fireEvent.change(screen.getByLabelText('Debt balance'), { target: { value: '-1' } })
    expect(netWorth.getAllByText('500.50')).toHaveLength(2)
    fireEvent.click(screen.getByRole('button', { name: 'Remove asset' }))
    expect(netWorth.getAllByText('0.00')).toHaveLength(3)
    expect(fetch).toHaveBeenCalledTimes(1)
  })

  it('resets the previous client error while loading the next client', async () => {
    const nextLoad = deferred()
    fetch.mockResolvedValueOnce(response({}, false)).mockReturnValueOnce(nextLoad.promise)
    const rendered = render(<ClientSnapshot client={{ id: 1 }} />)
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Unable to load the financial snapshot.',
    )

    rendered.rerender(<ClientSnapshot client={{ id: 2 }} />)
    expect(screen.getByRole('status')).toHaveTextContent('Loading financial snapshot')
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    await act(async () => nextLoad.resolve(response(withIncome('Client two'))))
    expect(screen.getByLabelText('Income description')).toHaveValue('Client two')
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('clears saved status and previous rows during a client switch', async () => {
    const nextLoad = deferred()
    fetch
      .mockResolvedValueOnce(response(withIncome('Client one')))
      .mockResolvedValueOnce(response(withIncome('Client one saved')))
      .mockReturnValueOnce(nextLoad.promise)
    const rendered = render(<ClientSnapshot client={{ id: 1 }} />)
    await screen.findByRole('button', { name: 'Save snapshot' })
    fireEvent.click(screen.getByRole('button', { name: 'Save snapshot' }))
    expect(await screen.findByText('Financial snapshot saved.')).toBeInTheDocument()

    rendered.rerender(<ClientSnapshot client={{ id: 2 }} />)
    expect(screen.getByRole('status')).toHaveTextContent('Loading financial snapshot')
    expect(screen.queryByText('Financial snapshot saved.')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Income description')).not.toBeInTheDocument()
    await act(async () => nextLoad.resolve(response(withIncome('Client two'))))
    expect(screen.getByLabelText('Income description')).toHaveValue('Client two')
    expect(screen.queryByText('Financial snapshot saved.')).not.toBeInTheDocument()
  })

  it('ignores a stale load even after switching back to the original client', async () => {
    const firstLoad = deferred()
    fetch
      .mockReturnValueOnce(firstLoad.promise)
      .mockResolvedValueOnce(response(withIncome('Client two')))
      .mockResolvedValueOnce(response(withIncome('Client one latest')))
    const rendered = render(<ClientSnapshot client={{ id: 1 }} />)
    rendered.rerender(<ClientSnapshot client={{ id: 2 }} />)
    expect(await screen.findByLabelText('Income description')).toHaveValue('Client two')
    rendered.rerender(<ClientSnapshot client={{ id: 1 }} />)
    expect(await screen.findByLabelText('Income description')).toHaveValue('Client one latest')
    await act(async () => firstLoad.resolve(response(withIncome('Client one stale'))))
    expect(screen.getByLabelText('Income description')).toHaveValue('Client one latest')
  })

  it.each(['success', 'failure'])(
    'ignores stale save %s without interrupting the new client save',
    async (outcome) => {
      const oldSave = deferred()
      const newSave = deferred()
      fetch
        .mockResolvedValueOnce(response(withIncome('Client one')))
        .mockReturnValueOnce(oldSave.promise)
        .mockResolvedValueOnce(response(withIncome('Client two')))
        .mockReturnValueOnce(newSave.promise)
      const rendered = render(<ClientSnapshot client={{ id: 1 }} />)
      await screen.findByRole('button', { name: 'Save snapshot' })
      fireEvent.click(screen.getByRole('button', { name: 'Save snapshot' }))
      rendered.rerender(<ClientSnapshot client={{ id: 2 }} />)
      expect(await screen.findByLabelText('Income description')).toHaveValue('Client two')
      fireEvent.click(screen.getByRole('button', { name: 'Save snapshot' }))
      expect(screen.getByRole('button', { name: 'Saving...' })).toBeDisabled()

      await act(async () => {
        if (outcome === 'success') oldSave.resolve(response(withIncome('Stale save')))
        else oldSave.reject(new Error('Stale failure'))
      })
      expect(screen.getByLabelText('Income description')).toHaveValue('Client two')
      expect(screen.getByRole('button', { name: 'Saving...' })).toBeDisabled()
      expect(screen.queryByRole('alert')).not.toBeInTheDocument()
      expect(screen.queryByText('Financial snapshot saved.')).not.toBeInTheDocument()

      await act(async () => newSave.resolve(response(withIncome('Client two saved'))))
      expect(screen.getByLabelText('Income description')).toHaveValue('Client two saved')
      expect(screen.getByText('Financial snapshot saved.')).toBeInTheDocument()
    },
  )

  it('ignores a stale save after switching back to the same client', async () => {
    const oldSave = deferred()
    fetch
      .mockResolvedValueOnce(response(withIncome('Client one')))
      .mockReturnValueOnce(oldSave.promise)
      .mockResolvedValueOnce(response(withIncome('Client two')))
      .mockResolvedValueOnce(response(withIncome('Client one reloaded')))
    const rendered = render(<ClientSnapshot client={{ id: 1 }} />)
    await screen.findByRole('button', { name: 'Save snapshot' })
    fireEvent.click(screen.getByRole('button', { name: 'Save snapshot' }))
    rendered.rerender(<ClientSnapshot client={{ id: 2 }} />)
    expect(await screen.findByLabelText('Income description')).toHaveValue('Client two')
    rendered.rerender(<ClientSnapshot client={{ id: 1 }} />)
    expect(await screen.findByLabelText('Income description')).toHaveValue('Client one reloaded')

    await act(async () => oldSave.resolve(response(withIncome('Stale save'))))
    expect(screen.getByLabelText('Income description')).toHaveValue('Client one reloaded')
    expect(screen.queryByText('Financial snapshot saved.')).not.toBeInTheDocument()
  })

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

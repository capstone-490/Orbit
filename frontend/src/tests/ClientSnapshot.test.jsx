// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import '@testing-library/jest-dom/vitest'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { API_BASE_URL } from '../api/client'
import ClientSnapshot from '../components/client_profile/ClientSnapshot'

const CLIENT_1 = '0195a1b2-c3d4-7e5f-8a9b-000000000001'
const CLIENT_2 = '0195a1b2-c3d4-7e5f-8a9b-000000000002'
const SNAPSHOT_1 = '0195a1b2-c3d4-7e5f-8a9b-111111111111'

const emptySnapshotDetail = {
  snapshot: {
    id: SNAPSHOT_1,
    version_number: 1,
    as_of_date: '2026-12-08',
    status: 'draft',
  },
  expenses: [],
  incomes: [],
  assets: [],
  debts: [],
}

const response = (body, ok = true, status = ok ? 200 : 500) => ({
  ok,
  status,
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
  ...emptySnapshotDetail,
  incomes: [{ id: 'inc-1', description, amount: '100', frequency: 'weekly' }],
})

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn())
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

async function renderSnapshot(snapshot = emptySnapshotDetail) {
  fetch.mockResolvedValueOnce(response(snapshot))
  render(<ClientSnapshot client={{ id: CLIENT_1 }} />)
  await screen.findByRole('button', { name: 'Save snapshot' })
}

describe('financial snapshot', () => {
  it('exposes an accessible named financial snapshot region', async () => {
    await renderSnapshot()
    expect(screen.getByRole('region', { name: 'Financial snapshot' })).toBeVisible()
  })

  it('treats 404 on latest snapshot as a clean empty state and creates via POST on save', async () => {
    fetch.mockResolvedValueOnce(response({ detail: 'Not found' }, false, 404))
    render(<ClientSnapshot client={{ id: CLIENT_1 }} />)

    await screen.findByRole('button', { name: 'Save snapshot' })
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()

    fetch.mockResolvedValueOnce(response(emptySnapshotDetail, true, 201))
    fireEvent.click(screen.getByRole('button', { name: 'Save snapshot' }))

    expect(await screen.findByText('Financial snapshot saved.')).toBeInTheDocument()
    expect(fetch).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/clients/${CLIENT_1}/financial-snapshots`,
      expect.objectContaining({ method: 'POST' }),
    )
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
    fetch
      .mockResolvedValueOnce(
        response({ detail: 'Unable to load the financial snapshot.' }, false, 500),
      )
      .mockReturnValueOnce(nextLoad.promise)

    const rendered = render(<ClientSnapshot client={{ id: CLIENT_1 }} />)
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Unable to load the financial snapshot.',
    )

    rendered.rerender(<ClientSnapshot client={{ id: CLIENT_2 }} />)
    expect(screen.getByRole('status')).toHaveTextContent('Loading financial snapshot')
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()

    await act(async () => nextLoad.resolve(response(withIncome('Client two'))))
    expect(screen.getByLabelText('Income description')).toHaveValue('Client two')
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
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

  it('saves all categories via PUT on an existing draft and displays returned data', async () => {
    await renderSnapshot()
    const saved = {
      ...emptySnapshotDetail,
      incomes: [{ id: 'inc-1', description: 'Salary', amount: '100', frequency: 'weekly' }],
      expenses: [{ id: 'exp-1', description: 'Rent', amount: '10', frequency: 'annually' }],
      assets: [{ id: 'ast-1', description: 'House', value: '500' }],
      debts: [{ id: 'dbt-1', description: 'Loan', balance: '50', interest_rate: '2' }],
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
      `${API_BASE_URL}/clients/${CLIENT_1}/financial-snapshots/${SNAPSHOT_1}`,
      expect.objectContaining({
        method: 'PUT',
        body: JSON.stringify({
          expenses: [{ description: 'Rent', amount: 10, frequency: 'annually' }],
          incomes: [{ description: 'Salary', amount: 100, frequency: 'weekly' }],
          assets: [{ description: 'House', value: 500 }],
          debts: [{ description: 'Loan', balance: 50, interest_rate: 2 }],
        }),
      }),
    )
    expect(screen.getByLabelText('Income description')).toHaveValue('Salary')
    expect(screen.getByLabelText('Debt balance')).toHaveValue(50)
  })

  it('shows load and save errors', async () => {
    fetch.mockResolvedValueOnce(
      response({ detail: 'Unable to load the financial snapshot.' }, false, 500),
    )
    const rendered = render(<ClientSnapshot client={{ id: CLIENT_1 }} />)
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Unable to load the financial snapshot.',
    )
    rendered.unmount()

    await renderSnapshot()
    fetch.mockResolvedValueOnce(response({ detail: 'Cannot save' }, false, 400))
    fireEvent.click(screen.getByRole('button', { name: 'Save snapshot' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Cannot save')
  })
})

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  createFinancialSnapshot,
  finalizeFinancialSnapshot,
  getLatestFinancialSnapshot,
  replaceFinancialSnapshot,
} from '../../api/financials'
import { calculateSnapshotTotals, formatSnapshotAmount as formatAmount } from './snapshotTotals'

const emptyExpense = () => ({
  description: '',
  amount: '',
  frequency: 'monthly',
})

const emptyIncome = () => ({
  description: '',
  amount: '',
  frequency: 'annually',
})

const emptyAsset = () => ({
  description: '',
  value: '',
})

const emptyDebt = () => ({
  description: '',
  balance: '',
  interest_rate: '',
})

function ClientSnapshot({ client }) {
  return <ClientSnapshotForClient key={client.id} clientId={client.id} />
}

function ClientSnapshotForClient({ clientId }) {
  const [snapshotMeta, setSnapshotMeta] = useState(null)
  const [expenses, setExpenses] = useState([])
  const [income, setIncome] = useState([])
  const [assets, setAssets] = useState([])
  const [debts, setDebts] = useState([])
  const [dirty, setDirty] = useState(false)

  const totals = useMemo(
    () => calculateSnapshotTotals(expenses, income, assets, debts),
    [expenses, income, assets, debts],
  )

  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [finalizing, setFinalizing] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const nextTemporaryId = useRef(0)

  const isFinalized = snapshotMeta?.status === 'finalized'
  const isBusy = saving || finalizing

  const applySnapshot = useCallback((detail) => {
    if (!detail) {
      setSnapshotMeta(null)
      setExpenses([])
      setIncome([])
      setAssets([])
      setDebts([])
      setDirty(false)
      return
    }

    setSnapshotMeta(detail.snapshot ?? null)
    setExpenses(
      (detail.expenses ?? []).map(({ id, description, amount, frequency }) => ({
        id,
        description,
        amount: String(amount),
        frequency,
      })),
    )
    setIncome(
      (detail.incomes ?? []).map(({ id, description, amount, frequency }) => ({
        id,
        description,
        amount: String(amount),
        frequency,
      })),
    )
    setAssets(
      (detail.assets ?? []).map(({ id, description, value }) => ({
        id,
        description,
        value: String(value),
      })),
    )
    setDebts(
      (detail.debts ?? []).map(({ id, description, balance, interest_rate }) => ({
        id,
        description,
        balance: String(balance),
        interest_rate: String(interest_rate),
      })),
    )
    setDirty(false)
  }, [])

  const addEntry = (setEntries, createEntry) => {
    const id = `new-${nextTemporaryId.current++}`
    setEntries((current) => [...current, { ...createEntry(), id }])
    setDirty(true)
  }

  useEffect(() => {
    const controller = new AbortController()

    getLatestFinancialSnapshot(clientId, { signal: controller.signal })
      .then((detail) => {
        applySnapshot(detail)
        setError('')
      })
      .catch((fetchError) => {
        if (fetchError.name === 'AbortError') return
        setError(fetchError.message || 'Unable to load the financial snapshot.')
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })

    return () => controller.abort()
  }, [clientId, applySnapshot])

  const updateExpense = (id, field, value) => {
    setExpenses((current) =>
      current.map((expense) => (expense.id === id ? { ...expense, [field]: value } : expense)),
    )
    setDirty(true)
  }

  const updateIncome = (id, field, value) => {
    setIncome((current) => current.map((inc) => (inc.id === id ? { ...inc, [field]: value } : inc)))
    setDirty(true)
  }

  const updateAsset = (id, field, value) => {
    setAssets((current) =>
      current.map((asset) => (asset.id === id ? { ...asset, [field]: value } : asset)),
    )
    setDirty(true)
  }

  const updateDebt = (id, field, value) => {
    setDebts((current) =>
      current.map((debt) => (debt.id === id ? { ...debt, [field]: value } : debt)),
    )
    setDirty(true)
  }

  const validateEntries = () => {
    if (
      expenses.some(
        (expense) =>
          !expense.description.trim() ||
          !Number.isFinite(Number(expense.amount)) ||
          Number(expense.amount) <= 0,
      )
    ) {
      return 'Each expense needs a description and an amount greater than zero.'
    }

    if (
      income.some(
        (inc) =>
          !inc.description.trim() ||
          !Number.isFinite(Number(inc.amount)) ||
          Number(inc.amount) <= 0,
      )
    ) {
      return 'Each income item needs a description and an amount greater than zero.'
    }

    if (
      assets.some(
        (asset) =>
          !asset.description.trim() ||
          !Number.isFinite(Number(asset.value)) ||
          Number(asset.value) <= 0,
      )
    ) {
      return 'Each asset needs a description and a value greater than zero.'
    }

    if (
      debts.some(
        (debt) =>
          !debt.description.trim() ||
          !Number.isFinite(Number(debt.balance)) ||
          Number(debt.balance) <= 0 ||
          !Number.isFinite(Number(debt.interest_rate)) ||
          Number(debt.interest_rate) < 0,
      )
    ) {
      return 'Each debt needs a description, balance greater than zero, and a non-negative interest rate.'
    }

    return ''
  }

  const buildPayload = () => ({
    expenses: expenses.map(({ description, amount, frequency }) => ({
      description: description.trim(),
      amount: Number(amount),
      frequency,
    })),
    incomes: income.map(({ description, amount, frequency }) => ({
      description: description.trim(),
      amount: Number(amount),
      frequency,
    })),
    assets: assets.map(({ description, value }) => ({
      description: description.trim(),
      value: Number(value),
    })),
    debts: debts.map(({ description, balance, interest_rate }) => ({
      description: description.trim(),
      balance: Number(balance),
      interest_rate: Number(interest_rate),
    })),
  })

  const handleSave = async (event) => {
    event.preventDefault()
    if (isFinalized || isBusy) return

    setError('')
    setSuccess('')

    const validationError = validateEntries()
    if (validationError) {
      setError(validationError)
      return
    }

    setSaving(true)
    try {
      const payload = buildPayload()
      const saved = snapshotMeta
        ? await replaceFinancialSnapshot(clientId, snapshotMeta.id, payload)
        : await createFinancialSnapshot(clientId, payload)

      applySnapshot(saved)
      setSuccess('Financial snapshot saved.')
    } catch (saveError) {
      setError(saveError.message || 'Unable to save the financial snapshot.')
    } finally {
      setSaving(false)
    }
  }

  const handleStartNewDraft = async () => {
    if (isBusy) return
    setError('')
    setSuccess('')
    setSaving(true)

    try {
      const draft = await createFinancialSnapshot(clientId, { clone_from_latest: true })
      applySnapshot(draft)
      setSuccess(`Started draft snapshot v${draft.snapshot.version_number}.`)
    } catch (draftError) {
      setError(draftError.message || 'Unable to start a new draft snapshot.')
    } finally {
      setSaving(false)
    }
  }

  const handleFinalize = async () => {
    if (!snapshotMeta || isFinalized || isBusy) return
    if (dirty) {
      setError('Save your changes before finalizing this snapshot.')
      return
    }

    setError('')
    setSuccess('')
    setFinalizing(true)

    try {
      const finalized = await finalizeFinancialSnapshot(clientId, snapshotMeta.id)
      applySnapshot(finalized)
      setSuccess(`Snapshot v${finalized.snapshot.version_number} finalized.`)
    } catch (finalizeError) {
      setError(finalizeError.message || 'Unable to finalize the financial snapshot.')
    } finally {
      setFinalizing(false)
    }
  }

  if (loading) return <p role="status">Loading financial snapshot...</p>

  return (
    <section className="client-snapshot" aria-label="Financial snapshot">
      {snapshotMeta && (
        <div className="client-section-header">
          <p role="status">
            <strong>Snapshot v{snapshotMeta.version_number}</strong> · As of{' '}
            {snapshotMeta.as_of_date} · {isFinalized ? 'Finalized (read-only)' : 'Draft'}
          </p>
          {isFinalized && (
            <button
              type="button"
              className="client-save-button"
              disabled={isBusy}
              onClick={() => void handleStartNewDraft()}
            >
              {saving ? 'Creating draft...' : 'Start New Draft'}
            </button>
          )}
        </div>
      )}

      {error && (
        <p className="clients-error" role="alert">
          {error}
        </p>
      )}
      {success && (
        <p className="client-profile-success" role="status">
          {success}
        </p>
      )}

      <form onSubmit={handleSave}>
        <p>Preview totals include valid positive amounts, including unsaved changes.</p>

        {/* Income Section */}
        <fieldset className="client-snapshot-section client-snapshot-income">
          <legend>Income Source</legend>
          <div className="client-snapshot-totals">
            <div>
              <span>Weekly</span>
              <strong>{formatAmount(totals.income.weekly_total)}</strong>
            </div>
            <div>
              <span>Monthly</span>
              <strong>{formatAmount(totals.income.monthly_total)}</strong>
            </div>
            <div>
              <span>Annual</span>
              <strong>{formatAmount(totals.income.annual_total)}</strong>
            </div>
          </div>
          {!isFinalized && (
            <button
              type="button"
              className="client-save-button"
              disabled={isBusy}
              onClick={() => addEntry(setIncome, emptyIncome)}
            >
              Add income
            </button>
          )}
          {income.length === 0 ? (
            <p className="client-snapshot-empty">No income added yet.</p>
          ) : (
            <div className="client-snapshot-list">
              {income.map((inc) => (
                <div className="client-snapshot-expense" key={inc.id}>
                  <label>
                    Income
                    <input
                      type="text"
                      aria-label="Income description"
                      maxLength={120}
                      disabled={isFinalized || isBusy}
                      value={inc.description}
                      onChange={(event) => updateIncome(inc.id, 'description', event.target.value)}
                    />
                  </label>
                  <label>
                    Amount
                    <input
                      type="number"
                      aria-label="Income amount"
                      min="0.01"
                      step="0.01"
                      disabled={isFinalized || isBusy}
                      value={inc.amount}
                      onChange={(event) => updateIncome(inc.id, 'amount', event.target.value)}
                    />
                  </label>
                  <label>
                    Frequency
                    <select
                      aria-label="Income frequency"
                      disabled={isFinalized || isBusy}
                      value={inc.frequency}
                      onChange={(event) => updateIncome(inc.id, 'frequency', event.target.value)}
                    >
                      <option value="weekly">Weekly</option>
                      <option value="monthly">Monthly</option>
                      <option value="annually">Annually</option>
                    </select>
                  </label>
                  {!isFinalized && (
                    <button
                      type="button"
                      className="client-snapshot-remove"
                      disabled={isBusy}
                      aria-label={`Remove ${inc.description || 'income'}`}
                      onClick={() => {
                        setIncome((current) => current.filter((item) => item.id !== inc.id))
                        setDirty(true)
                      }}
                    >
                      Remove
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
        </fieldset>

        {/* Expenses Section */}
        <fieldset className="client-snapshot-section client-snapshot-expenses">
          <legend>Expenses</legend>
          <div className="client-snapshot-totals">
            <div>
              <span>Weekly</span>
              <strong>{formatAmount(totals.expenses.weekly_total)}</strong>
            </div>
            <div>
              <span>Monthly</span>
              <strong>{formatAmount(totals.expenses.monthly_total)}</strong>
            </div>
            <div>
              <span>Annual</span>
              <strong>{formatAmount(totals.expenses.annual_total)}</strong>
            </div>
          </div>
          {!isFinalized && (
            <button
              type="button"
              className="client-save-button"
              disabled={isBusy}
              onClick={() => addEntry(setExpenses, emptyExpense)}
            >
              Add expense
            </button>
          )}
          {expenses.length === 0 ? (
            <p className="client-snapshot-empty">No expenses added yet.</p>
          ) : (
            <div className="client-snapshot-list">
              {expenses.map((expense) => (
                <div className="client-snapshot-expense" key={expense.id}>
                  <label>
                    Expense
                    <input
                      type="text"
                      aria-label="Expense description"
                      maxLength={120}
                      disabled={isFinalized || isBusy}
                      value={expense.description}
                      onChange={(event) =>
                        updateExpense(expense.id, 'description', event.target.value)
                      }
                    />
                  </label>
                  <label>
                    Amount
                    <input
                      type="number"
                      aria-label="Expense amount"
                      min="0.01"
                      step="0.01"
                      disabled={isFinalized || isBusy}
                      value={expense.amount}
                      onChange={(event) => updateExpense(expense.id, 'amount', event.target.value)}
                    />
                  </label>
                  <label>
                    Frequency
                    <select
                      aria-label="Expense frequency"
                      disabled={isFinalized || isBusy}
                      value={expense.frequency}
                      onChange={(event) =>
                        updateExpense(expense.id, 'frequency', event.target.value)
                      }
                    >
                      <option value="weekly">Weekly</option>
                      <option value="monthly">Monthly</option>
                      <option value="annually">Annually</option>
                    </select>
                  </label>
                  {!isFinalized && (
                    <button
                      type="button"
                      className="client-snapshot-remove"
                      disabled={isBusy}
                      aria-label={`Remove ${expense.description || 'expense'}`}
                      onClick={() => {
                        setExpenses((current) => current.filter((item) => item.id !== expense.id))
                        setDirty(true)
                      }}
                    >
                      Remove
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
        </fieldset>

        {/* Assets Section */}
        <fieldset className="client-snapshot-section client-snapshot-assets">
          <legend>Assets</legend>
          <div className="client-snapshot-totals">
            <div>
              <span>Total</span>
              <strong>{formatAmount(totals.assets.total)}</strong>
            </div>
          </div>
          {!isFinalized && (
            <button
              type="button"
              className="client-save-button"
              disabled={isBusy}
              onClick={() => addEntry(setAssets, emptyAsset)}
            >
              Add asset
            </button>
          )}
          {assets.length === 0 ? (
            <p className="client-snapshot-empty">No assets added yet.</p>
          ) : (
            <div className="client-snapshot-list">
              {assets.map((asset) => (
                <div className="client-snapshot-expense" key={asset.id}>
                  <label>
                    Asset
                    <input
                      type="text"
                      aria-label="Asset description"
                      maxLength={120}
                      disabled={isFinalized || isBusy}
                      value={asset.description}
                      onChange={(event) => updateAsset(asset.id, 'description', event.target.value)}
                    />
                  </label>
                  <label>
                    Value
                    <input
                      type="number"
                      aria-label="Asset value"
                      min="0.01"
                      step="0.01"
                      disabled={isFinalized || isBusy}
                      value={asset.value}
                      onChange={(event) => updateAsset(asset.id, 'value', event.target.value)}
                    />
                  </label>
                  {!isFinalized && (
                    <button
                      type="button"
                      className="client-snapshot-remove"
                      disabled={isBusy}
                      aria-label={`Remove ${asset.description || 'asset'}`}
                      onClick={() => {
                        setAssets((current) => current.filter((item) => item.id !== asset.id))
                        setDirty(true)
                      }}
                    >
                      Remove
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
        </fieldset>

        {/* Debts Section */}
        <fieldset className="client-snapshot-section client-snapshot-debts">
          <legend>Debts</legend>
          <div className="client-snapshot-totals">
            <div>
              <span>Total</span>
              <strong>{formatAmount(totals.debts.total)}</strong>
            </div>
          </div>
          {!isFinalized && (
            <button
              type="button"
              className="client-save-button"
              disabled={isBusy}
              onClick={() => addEntry(setDebts, emptyDebt)}
            >
              Add debt
            </button>
          )}
          {debts.length === 0 ? (
            <p className="client-snapshot-empty">No debts added yet.</p>
          ) : (
            <div className="client-snapshot-list">
              {debts.map((debt) => (
                <div className="client-snapshot-expense" key={debt.id}>
                  <label>
                    Debt
                    <input
                      type="text"
                      aria-label="Debt description"
                      maxLength={120}
                      disabled={isFinalized || isBusy}
                      value={debt.description}
                      onChange={(event) => updateDebt(debt.id, 'description', event.target.value)}
                    />
                  </label>
                  <label>
                    Balance
                    <input
                      type="number"
                      aria-label="Debt balance"
                      min="0.01"
                      step="0.01"
                      disabled={isFinalized || isBusy}
                      value={debt.balance}
                      onChange={(event) => updateDebt(debt.id, 'balance', event.target.value)}
                    />
                  </label>
                  <label>
                    Interest Rate (%)
                    <input
                      type="number"
                      aria-label="Interest rate"
                      min="0"
                      step="0.01"
                      disabled={isFinalized || isBusy}
                      value={debt.interest_rate}
                      onChange={(event) => updateDebt(debt.id, 'interest_rate', event.target.value)}
                    />
                  </label>
                  {!isFinalized && (
                    <button
                      type="button"
                      className="client-snapshot-remove"
                      disabled={isBusy}
                      aria-label={`Remove ${debt.description || 'debt'}`}
                      onClick={() => {
                        setDebts((current) => current.filter((item) => item.id !== debt.id))
                        setDirty(true)
                      }}
                    >
                      Remove
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
        </fieldset>

        {/* Revenue Section */}
        <fieldset className="client-snapshot-revenue">
          <legend className="client-snapshot-visually-hidden">Revenue calculation</legend>
          <div>
            <span>Weekly Revenue</span>
            <strong>{formatAmount(totals.revenue.weekly_total)}</strong>
          </div>
          <div>
            <span>Monthly Revenue</span>
            <strong>{formatAmount(totals.revenue.monthly_total)}</strong>
          </div>
          <div>
            <span>Annual Revenue</span>
            <strong>{formatAmount(totals.revenue.annual_total)}</strong>
          </div>
        </fieldset>

        {/* Net Worth Summary */}
        <fieldset className="client-snapshot-net-worth">
          <legend className="client-snapshot-visually-hidden">Net worth calculation</legend>
          <div>
            <span>Total Assets</span>
            <strong>{formatAmount(totals.assets.total)}</strong>
          </div>
          <div>
            <span>Total Debts</span>
            <strong>{formatAmount(totals.debts.total)}</strong>
          </div>
          <div className="net-worth-line">
            <span>Net Worth</span>
            <strong>{formatAmount(totals.net_worth)}</strong>
          </div>
        </fieldset>

        {!isFinalized && (
          <div className="client-modal-actions">
            {snapshotMeta && (
              <button
                type="button"
                className="client-cancel-button"
                disabled={isBusy}
                onClick={() => void handleFinalize()}
              >
                {finalizing ? 'Finalizing...' : 'Finalize snapshot'}
              </button>
            )}
            <button type="submit" className="client-save-button" disabled={isBusy}>
              {saving ? 'Saving...' : 'Save snapshot'}
            </button>
          </div>
        )}
      </form>
    </section>
  )
}

export default ClientSnapshot

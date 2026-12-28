// @vitest-environment jsdom
// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import ClientFormModal from '../components/client_profile/ClientFormModal'

const client = {
  display_name: 'Alice Smith',
  email: 'alice@example.com',
  phone: '514-555-1111',
  address: 'Example Street',
  date_of_birth: '1984-05-10',
  occupation: 'Teacher',
  onboarding_stage: 'financial_plan',
  status: 'active',
}

const financialSummary = {
  annual_income: '95000.00',
  risk_tolerance: 'moderate',
  target_retirement_age: 0,
}

function renderForm(mode = 'edit', initialClient = client, initialSummary = financialSummary) {
  const onSubmit = vi.fn()
  render(
    <ClientFormModal
      mode={mode}
      client={initialClient}
      financialSummary={initialSummary}
      onSubmit={onSubmit}
      onClose={vi.fn()}
      saving={false}
    />,
  )
  return onSubmit
}

afterEach(cleanup)

describe('Client form', () => {
  it('initializes existing values including zero and submits no unchanged fields', () => {
    const onSubmit = renderForm()

    expect(screen.getByLabelText(/Full Name/i)).toHaveValue('Alice Smith')
    expect(screen.getByLabelText('Occupation')).toHaveValue('Teacher')
    expect(screen.getByLabelText('Date of Birth')).toHaveValue('1984-05-10')
    expect(screen.getByLabelText('Planning Stage')).toHaveValue('financial_plan')
    expect(screen.getByLabelText('Annual income')).toHaveValue(95000)
    expect(screen.getByLabelText('Risk tolerance')).toHaveValue('moderate')
    expect(screen.getByLabelText('Target retirement age')).toHaveValue(0)

    fireEvent.change(screen.getByLabelText('Annual income'), { target: { value: '95000' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }))

    expect(onSubmit).toHaveBeenCalledWith({
      clientPayload: {},
      summaryPayload: {},
      hasClientChanges: false,
      hasSummaryChanges: false,
    })
  })

  it('submits only changed fields split into clientPayload and summaryPayload', () => {
    const onSubmit = renderForm()

    for (const label of [
      'Address',
      'Occupation',
      'Planning Stage',
      'Date of Birth',
      'Annual income',
      'Risk tolerance',
      'Target retirement age',
    ]) {
      fireEvent.change(screen.getByLabelText(label), { target: { value: '' } })
    }
    fireEvent.change(screen.getByLabelText(/Full Name/i), { target: { value: ' Alice Jones ' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }))

    expect(onSubmit).toHaveBeenCalledWith({
      clientPayload: {
        display_name: 'Alice Jones',
        address: null,
        occupation: null,
        onboarding_stage: null,
        date_of_birth: null,
      },
      summaryPayload: {
        annual_income: null,
        risk_tolerance: null,
        target_retirement_age: null,
      },
      hasClientChanges: true,
      hasSummaryChanges: true,
    })
  })

  it('does not send cleared required full name', () => {
    const onSubmit = renderForm()
    fireEvent.change(screen.getByLabelText(/Full Name/i), { target: { value: '  ' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }))

    expect(screen.getByRole('alert')).toHaveTextContent('Full name is required.')
    expect(onSubmit).not.toHaveBeenCalled()
  })

  it('keeps new client fields empty and omits optional blanks', () => {
    const onSubmit = renderForm('add', null, null)

    fireEvent.change(screen.getByLabelText(/Full Name/i), { target: { value: ' New Client ' } })
    fireEvent.change(screen.getByLabelText(/Email/i), { target: { value: 'New@Example.com' } })
    fireEvent.change(screen.getByLabelText(/Phone Number/i), { target: { value: '514-555-1234' } })
    fireEvent.change(screen.getByLabelText('Annual income'), { target: { value: '0' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save Client' }))

    expect(onSubmit).toHaveBeenCalledWith({
      clientPayload: {
        display_name: 'New Client',
        email: 'new@example.com',
        phone: '514-555-1234',
      },
      summaryPayload: {
        annual_income: 0,
      },
      hasClientChanges: true,
      hasSummaryChanges: true,
    })
  })
})

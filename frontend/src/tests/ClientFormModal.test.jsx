// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import ClientFormModal from '../components/client_profile/ClientFormModal'

const client = {
  name: 'Alice Smith',
  email: 'alice@example.com',
  phone_number: '514-555-1111',
  address: 'Example Street',
  age: 42,
  occupation: 'Teacher',
  timeline: 'Financial Plan',
  annual_income: '95000.00',
  risk_tolerance: 'Moderate',
  target_retirement_age: 0,
}

function renderForm(mode = 'edit', initialClient = client) {
  const onSubmit = vi.fn()
  render(
    <ClientFormModal
      mode={mode}
      client={initialClient}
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
    expect(screen.getByLabelText('Full Name')).toHaveValue('Alice Smith')
    expect(screen.getByLabelText('Occupation')).toHaveValue('Teacher')
    expect(screen.getByLabelText('Annual income')).toHaveValue(95000)
    expect(screen.getByLabelText('Target retirement age')).toHaveValue(0)
    expect(screen.getByLabelText('Timeline')).toHaveValue('Financial Plan')
    expect(screen.getByLabelText('Risk tolerance')).toHaveValue('Moderate')
    expect(screen.getByLabelText(/Date of Birth/)).toHaveValue('')
    fireEvent.change(screen.getByLabelText('Annual income'), { target: { value: '95000' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }))
    expect(onSubmit).toHaveBeenCalledWith({})
  })

  it('submits only changed fields and nulls for explicitly cleared optional fields', () => {
    const onSubmit = renderForm()
    for (const label of [
      'Address',
      'Occupation',
      'Timeline',
      'Annual income',
      'Risk tolerance',
      'Target retirement age',
    ]) {
      fireEvent.change(screen.getByLabelText(label), { target: { value: '' } })
    }
    fireEvent.change(screen.getByLabelText('Full Name'), { target: { value: ' Alice Jones ' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }))
    expect(onSubmit).toHaveBeenCalledWith({
      name: 'Alice Jones',
      address: null,
      occupation: null,
      timeline: null,
      annual_income: null,
      risk_tolerance: null,
      target_retirement_age: null,
    })
  })

  it('allows clearing the stored age without inventing a birth date', () => {
    const onSubmit = renderForm()
    fireEvent.click(screen.getByLabelText('Clear stored age'))
    fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }))
    expect(onSubmit).toHaveBeenCalledWith({ date_of_birth: null })
  })

  it('selecting a birth date cancels a pending age clear', () => {
    const onSubmit = renderForm()
    fireEvent.click(screen.getByLabelText('Clear stored age'))
    fireEvent.change(screen.getByLabelText(/Date of Birth/), { target: { value: '2000-01-01' } })
    expect(screen.getByLabelText('Clear stored age')).not.toBeChecked()
    fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }))
    expect(onSubmit).toHaveBeenCalledWith({ date_of_birth: '2000-01-01' })
  })

  it('does not send cleared required fields', () => {
    const onSubmit = renderForm()
    fireEvent.change(screen.getByLabelText('Full Name'), { target: { value: '  ' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }))
    expect(screen.getByRole('alert')).toHaveTextContent(
      'Name, email, and phone number are required.',
    )
    expect(onSubmit).not.toHaveBeenCalled()
  })

  it('keeps new client fields empty and omits optional blanks', () => {
    const onSubmit = renderForm('create')
    fireEvent.change(screen.getByLabelText(/Full Name/), { target: { value: ' New Client ' } })
    fireEvent.change(screen.getByLabelText(/Email/), { target: { value: 'new@example.com' } })
    fireEvent.change(screen.getByLabelText(/Phone Number/), { target: { value: '514-555-1234' } })
    fireEvent.change(screen.getByLabelText('Annual income'), { target: { value: '0' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save Client' }))
    expect(onSubmit).toHaveBeenCalledWith({
      name: 'New Client',
      email: 'new@example.com',
      phone_number: '514-555-1234',
      annual_income: 0,
    })
  })
})

// AI assistance used; to identify frontend test scenarios, develop test assertions, tests were reviewed and validated locally
// Below 50% AI-generated
// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import ProtectionForm from '../components/client_profile/ProtectionForm'

const PROTECTION_LABELS = [
  'Debt Repayment',
  'Income Replacement',
  'Mortgage Repayment',
  'Education Funding',
  'Final Expenses',
  'Emergency Fund',
]

const PROTECTION_NEED = {
  id: 'need-1',
  need_type: 'emergency_fund',
  amount: '15000.00',
  is_secured: false,
}

afterEach(() => {
  cleanup()
})

describe('ProtectionForm', () => {
  it('displays all predefined protection types', () => {
    render(<ProtectionForm onClose={vi.fn()} onSave={vi.fn()} />)
    for (const label of PROTECTION_LABELS) {
      expect(screen.getByRole('option', { name: label })).toBeInTheDocument()
    }
  })

  it('submits a valid protection need', async () => {
    const onSave = vi.fn().mockResolvedValue(undefined)
    const onClose = vi.fn()
    render(<ProtectionForm onClose={onClose} onSave={onSave} />)

    fireEvent.change(screen.getByLabelText('Protection type'), {
      target: { value: 'emergency_fund' },
    })
    fireEvent.change(screen.getByLabelText('Amount ($)'), {
      target: { value: '15000' },
    })
    fireEvent.click(screen.getByRole('radio', { name: 'Secured', exact: true }))
    fireEvent.click(screen.getByRole('button', { name: 'Save protection needs' }))

    await waitFor(() => {
      expect(onSave).toHaveBeenCalledWith([
        {
          need_type: 'emergency_fund',
          amount: 15000,
          is_secured: true,
        },
      ])
      expect(onClose).toHaveBeenCalledTimes(1)
    })
  })

  it('submits multiple protection needs', async () => {
    const onSave = vi.fn().mockResolvedValue(undefined)
    render(<ProtectionForm onClose={vi.fn()} onSave={onSave} />)

    fireEvent.change(screen.getByLabelText('Protection type'), {
      target: { value: 'emergency_fund' },
    })
    fireEvent.change(screen.getByLabelText('Amount ($)'), {
      target: { value: '15000' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Add another protection need' }))

    const types = screen.getAllByLabelText('Protection type')
    const amounts = screen.getAllByLabelText('Amount ($)')
    fireEvent.change(types[1], { target: { value: 'debt_repayment' } })
    fireEvent.change(amounts[1], { target: { value: '25000' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save protection needs' }))

    await waitFor(() => {
      expect(onSave).toHaveBeenCalledWith([
        {
          need_type: 'emergency_fund',
          amount: 15000,
          is_secured: false,
        },
        {
          need_type: 'debt_repayment',
          amount: 25000,
          is_secured: false,
        },
      ])
    })
  })

  it('restores existing protection details when editing', () => {
    render(<ProtectionForm protectionNeed={PROTECTION_NEED} onClose={vi.fn()} onSave={vi.fn()} />)
    expect(screen.getByRole('heading', { name: 'Edit protection need' })).toBeInTheDocument()
    expect(screen.getByLabelText('Protection type')).toHaveValue('emergency_fund')
    expect(screen.getByLabelText('Amount ($)')).toHaveValue(15000)
    expect(screen.getByRole('radio', { name: 'Not secured' })).toBeChecked()
    expect(
      screen.queryByRole('button', { name: 'Add another protection need' }),
    ).not.toBeInTheDocument()
  })

  it('submits updated protection details', async () => {
    const onSave = vi.fn().mockResolvedValue(undefined)
    render(<ProtectionForm protectionNeed={PROTECTION_NEED} onClose={vi.fn()} onSave={onSave} />)

    fireEvent.change(screen.getByLabelText('Amount ($)'), {
      target: { value: '30000' },
    })
    fireEvent.click(screen.getByRole('radio', { name: 'Secured', exact: true }))
    fireEvent.click(screen.getByRole('button', { name: 'Save changes' }))

    await waitFor(() => {
      expect(onSave).toHaveBeenCalledWith({
        need_type: 'emergency_fund',
        amount: 30000,
        is_secured: true,
      })
    })
  })

  it('displays an error when saving fails', async () => {
    const onSave = vi.fn().mockRejectedValue(new Error('Unable to save protection needs.'))
    const onClose = vi.fn()
    render(<ProtectionForm onClose={onClose} onSave={onSave} />)

    fireEvent.change(screen.getByLabelText('Protection type'), {
      target: { value: 'emergency_fund' },
    })
    fireEvent.change(screen.getByLabelText('Amount ($)'), {
      target: { value: '15000' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Save protection needs' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Unable to save protection needs.')
    expect(onClose).not.toHaveBeenCalled()
  })

  it('closes the form when Cancel is clicked', () => {
    const onClose = vi.fn()
    const onSave = vi.fn()
    render(<ProtectionForm onClose={onClose} onSave={onSave} />)
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(onClose).toHaveBeenCalledTimes(1)
    expect(onSave).not.toHaveBeenCalled()
  })
})

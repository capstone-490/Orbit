// AI assistance used; to identify frontend test scenarios, develop test assertions, tests were reviewed and validated locally
// Below 50% AI-generated
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import ProtectionForm from '../components/client_profile/ProtectionForm'

const PROTECTION_TYPES = [
  'Debt Repayment',
  'Income Replacement',
  'Mortgage Repayment',
  'Education Funding',
  'Final Expenses',
  'Emergency Fund',
]

const PROTECTION_NEED = {
  id: 1,
  type: 'Emergency Fund',
  amount: 15000,
  secured: false,
}

describe('ProtectionForm', () => {
  it('displays all predefined protection types', () => {
    render(<ProtectionForm onClose={vi.fn()} onSave={vi.fn()} />)

    for (const type of PROTECTION_TYPES) {
      expect(screen.getByRole('option', { name: type })).toBeInTheDocument()
    }
  })

  it('submits a valid protection need', async () => {
    const onSave = vi.fn().mockResolvedValue(undefined)
    const onClose = vi.fn()

    render(<ProtectionForm onClose={onClose} onSave={onSave} />)

    fireEvent.change(screen.getByLabelText('Protection type'), {
      target: { value: 'Emergency Fund' },
    })

    fireEvent.change(screen.getByLabelText('Amount ($)'), {
      target: { value: '15000' },
    })

    fireEvent.click(screen.getByRole('radio', { name: 'Secured', exact: true }))

    fireEvent.click(screen.getByRole('button', { name: 'Save protection needs' }))

    await waitFor(() => {
      expect(onSave).toHaveBeenCalledWith([
        {
          type: 'Emergency Fund',
          amount: 15000,
          secured: true,
        },
      ])

      expect(onClose).toHaveBeenCalledTimes(1)
    })
  })

  it('submits multiple protection needs', async () => {
    const onSave = vi.fn().mockResolvedValue(undefined)

    render(<ProtectionForm onClose={vi.fn()} onSave={onSave} />)

    fireEvent.change(screen.getByLabelText('Protection type'), {
      target: { value: 'Emergency Fund' },
    })

    fireEvent.change(screen.getByLabelText('Amount ($)'), {
      target: { value: '15000' },
    })

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Add another protection need',
      }),
    )

    const types = screen.getAllByLabelText('Protection type')
    const amounts = screen.getAllByLabelText('Amount ($)')

    fireEvent.change(types[1], {
      target: { value: 'Debt Repayment' },
    })

    fireEvent.change(amounts[1], {
      target: { value: '25000' },
    })

    fireEvent.click(screen.getByRole('button', { name: 'Save protection needs' }))

    await waitFor(() => {
      expect(onSave).toHaveBeenCalledWith([
        {
          type: 'Emergency Fund',
          amount: 15000,
          secured: false,
        },
        {
          type: 'Debt Repayment',
          amount: 25000,
          secured: false,
        },
      ])
    })
  })

  it('restores existing protection details when editing', () => {
    render(<ProtectionForm protectionNeed={PROTECTION_NEED} onClose={vi.fn()} onSave={vi.fn()} />)

    expect(screen.getByRole('heading', { name: 'Edit protection need' })).toBeInTheDocument()

    expect(screen.getByLabelText('Protection type')).toHaveValue('Emergency Fund')

    expect(screen.getByLabelText('Amount ($)')).toHaveValue(15000)

    expect(screen.getByRole('radio', { name: 'Not secured' })).toBeChecked()

    expect(
      screen.queryByRole('button', {
        name: 'Add another protection need',
      }),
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
        type: 'Emergency Fund',
        amount: 30000,
        secured: true,
      })
    })
  })

  it('displays an error when saving fails', async () => {
    const onSave = vi.fn().mockRejectedValue(new Error('Unable to save protection needs.'))
    const onClose = vi.fn()

    render(<ProtectionForm onClose={onClose} onSave={onSave} />)

    fireEvent.change(screen.getByLabelText('Protection type'), {
      target: { value: 'Emergency Fund' },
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

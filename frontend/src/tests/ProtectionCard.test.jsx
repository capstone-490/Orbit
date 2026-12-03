// AI assistance used; to identify frontend test scenarios, develop test assertions, tests were reviewed and validated locally
// Below 50% AI-generated
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import ProtectionCard from '../components/client_profile/ProtectionCard'

const PROTECTION_NEEDS = [
  {
    id: 1,
    type: 'Emergency Fund',
    amount: 15000,
    secured: false,
  },
  {
    id: 2,
    type: 'Mortgage Repayment',
    amount: 250000,
    secured: true,
  },
]

describe('ProtectionCard', () => {
  it('displays an empty state when no protection needs exist', () => {
    render(<ProtectionCard protectionNeeds={[]} />)

    expect(screen.getByText('No protection needs added yet')).toBeInTheDocument()
  })

  it('displays protection types, amounts and secured statuses', () => {
    render(<ProtectionCard protectionNeeds={PROTECTION_NEEDS} />)

    const emergencyFund = screen.getByText('Emergency Fund').closest('.protection-item')

    const mortgage = screen.getByText('Mortgage Repayment').closest('.protection-item')

    expect(within(emergencyFund).getByText('$15,000.00')).toBeInTheDocument()

    expect(within(emergencyFund).getByText('Not secured')).toBeInTheDocument()

    expect(within(mortgage).getByText('$250,000.00')).toBeInTheDocument()

    expect(within(mortgage).getByText('Secured')).toBeInTheDocument()
  })

  it('calls onAddDetails when Add protection is clicked', () => {
    const onAddDetails = vi.fn()

    render(<ProtectionCard protectionNeeds={[]} onAddDetails={onAddDetails} />)

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Add protection',
      }),
    )

    expect(onAddDetails).toHaveBeenCalledTimes(1)
  })

  it('calls onEdit with the selected protection need', () => {
    const onEdit = vi.fn()

    render(<ProtectionCard protectionNeeds={PROTECTION_NEEDS} onEdit={onEdit} />)

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Edit Emergency Fund',
      }),
    )

    expect(onEdit).toHaveBeenCalledWith(PROTECTION_NEEDS[0])
  })

  it('deletes the selected protection need after confirmation', async () => {
    const onDelete = vi.fn().mockResolvedValue(undefined)

    render(<ProtectionCard protectionNeeds={PROTECTION_NEEDS} onDelete={onDelete} />)

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Delete Emergency Fund',
      }),
    )

    const dialog = screen.getByRole('dialog')

    expect(dialog).toBeInTheDocument()

    fireEvent.click(
      within(dialog).getByRole('button', {
        name: 'Delete',
        exact: true,
      }),
    )

    await waitFor(() => {
      expect(onDelete).toHaveBeenCalledWith(1)

      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
  })

  it('does not delete a protection need when deletion is cancelled', () => {
    const onDelete = vi.fn()

    render(<ProtectionCard protectionNeeds={PROTECTION_NEEDS} onDelete={onDelete} />)

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Delete Emergency Fund',
      }),
    )

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Cancel',
      }),
    )

    expect(onDelete).not.toHaveBeenCalled()

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('displays a loading state', () => {
    render(<ProtectionCard loading />)

    expect(screen.getByText('Loading protection needs...')).toBeInTheDocument()

    expect(
      screen.getByRole('button', {
        name: 'Add protection',
      }),
    ).toBeDisabled()
  })

  it('displays an error when protection needs cannot be loaded', () => {
    render(<ProtectionCard error="Unable to load protection needs." />)

    expect(screen.getByRole('alert')).toHaveTextContent('Unable to load protection needs.')
  })
})

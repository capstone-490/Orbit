// AI assistance used; to identify frontend test scenarios, develop test assertions, tests were reviewed and validated locally
// Below 50% AI-generated
// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import GoalsCard from '../components/client_profile/GoalsCard'

const GOALS = [
  {
    id: 'goal-1',
    name: 'Emergency Fund',
    duration: 'short_term',
    goal_type: 'emergency_fund',
    category: 'Cash Reserve',
  },
  {
    id: 'goal-2',
    name: 'Buy a Home',
    duration: 'medium_term',
    goal_type: 'buy_home',
    category: 'Real Estate',
  },
  {
    id: 'goal-3',
    name: 'Retirement',
    duration: 'long_term',
    goal_type: 'retirement',
    category: 'Core Target',
  },
]

afterEach(() => {
  cleanup()
})

describe('GoalsCard', () => {
  it('displays an empty state when no goals exist', () => {
    render(<GoalsCard goals={[]} />)
    expect(screen.getByText('No financial goals added yet')).toBeInTheDocument()
  })

  it('groups financial goals by duration', () => {
    render(<GoalsCard goals={GOALS} />)
    const shortTerm = screen.getByText('SHORT-TERM').closest('section')
    const mediumTerm = screen.getByText('MID-RANGE').closest('section')
    const longTerm = screen.getByText('LONG-TERM').closest('section')

    expect(within(shortTerm).getByText('Emergency Fund')).toBeInTheDocument()
    expect(within(mediumTerm).getByText('Buy a Home')).toBeInTheDocument()
    expect(within(longTerm).getByText('Retirement')).toBeInTheDocument()
  })

  it('displays goal category tags', () => {
    render(<GoalsCard goals={GOALS} />)
    expect(screen.getByText('Cash Reserve')).toBeInTheDocument()
    expect(screen.getByText('Real Estate')).toBeInTheDocument()
    expect(screen.getByText('Core Target')).toBeInTheDocument()
  })

  it('calls onAddDetails when Add goals is clicked', () => {
    const onAddDetails = vi.fn()
    render(<GoalsCard goals={[]} onAddDetails={onAddDetails} />)
    fireEvent.click(screen.getByRole('button', { name: 'Add goals' }))
    expect(onAddDetails).toHaveBeenCalledTimes(1)
  })

  it('deletes the selected goal after confirmation', async () => {
    const onDelete = vi.fn().mockResolvedValue(undefined)
    render(<GoalsCard goals={GOALS} onDelete={onDelete} />)

    fireEvent.click(screen.getByRole('button', { name: 'Delete Emergency Fund' }))
    expect(screen.getByRole('alertdialog')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Delete goal' }))

    await waitFor(() => {
      expect(onDelete).toHaveBeenCalledWith('goal-1')
      expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
    })
  })

  it('does not delete a goal when deletion is cancelled', () => {
    const onDelete = vi.fn()
    render(<GoalsCard goals={GOALS} onDelete={onDelete} />)

    fireEvent.click(screen.getByRole('button', { name: 'Delete Emergency Fund' }))
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))

    expect(onDelete).not.toHaveBeenCalled()
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
  })
})

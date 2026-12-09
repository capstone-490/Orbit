// AI assistance used; to identify frontend test scenarios, develop test assertions, tests were reviewed and validated locally
// Below 50% AI-generated
// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import { listGoalTypes } from '../api/goals'
import GoalsForm from '../components/client_profile/GoalsForm'

vi.mock('../api/goals', () => ({
  listGoalTypes: vi.fn(),
}))

const GOAL_TYPES = [
  {
    code: 'emergency_fund',
    name: 'Emergency Fund',
    duration: 'short_term',
    category: 'Cash Reserve',
  },
  {
    code: 'buy_home',
    name: 'Buy a Home',
    duration: 'medium_term',
    category: 'Real Estate',
  },
  {
    code: 'retirement',
    name: 'Retirement',
    duration: 'long_term',
    category: 'Core Target',
  },
]

describe('GoalsForm', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    listGoalTypes.mockResolvedValue(GOAL_TYPES)
  })

  afterEach(() => {
    cleanup()
  })

  it('loads and displays predefined goal options', async () => {
    render(<GoalsForm goals={[]} onClose={vi.fn()} onSave={vi.fn()} />)
    expect(await screen.findByText('Emergency Fund')).toBeInTheDocument()
    expect(screen.getByText('Buy a Home')).toBeInTheDocument()
    expect(screen.getByText('Retirement')).toBeInTheDocument()
    expect(listGoalTypes).toHaveBeenCalledWith({ signal: expect.any(AbortSignal) })
  })

  it('submits selected predefined goals using v2 snake_case fields', async () => {
    const onSave = vi.fn().mockResolvedValue(undefined)
    render(<GoalsForm goals={[]} onClose={vi.fn()} onSave={onSave} />)

    fireEvent.click(await screen.findByRole('checkbox', { name: 'Emergency Fund' }))
    fireEvent.click(screen.getByRole('checkbox', { name: 'Retirement' }))
    fireEvent.click(screen.getByRole('button', { name: 'Save goals' }))

    await waitFor(() => {
      expect(onSave).toHaveBeenCalledWith({
        goalsToCreate: [
          { duration: 'short_term', goal_type: 'emergency_fund' },
          { duration: 'long_term', goal_type: 'retirement' },
        ],
        goalIdsToDelete: [],
      })
    })
  })

  it('submits a custom financial goal', async () => {
    const onSave = vi.fn().mockResolvedValue(undefined)
    render(<GoalsForm goals={[]} onClose={vi.fn()} onSave={onSave} />)

    fireEvent.click(await screen.findByRole('button', { name: 'Add custom goal' }))
    fireEvent.change(screen.getByLabelText('Goal description'), {
      target: { value: 'Start a business' },
    })
    fireEvent.change(screen.getByLabelText('Timeframe'), {
      target: { value: 'long_term' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Save goals' }))

    await waitFor(() => {
      expect(onSave).toHaveBeenCalledWith({
        goalsToCreate: [{ duration: 'long_term', goal_type: 'other', name: 'Start a business' }],
        goalIdsToDelete: [],
      })
    })
  })

  it('prevents saving incomplete custom goals', async () => {
    const onSave = vi.fn()
    render(<GoalsForm goals={[]} onClose={vi.fn()} onSave={onSave} />)

    fireEvent.click(await screen.findByRole('button', { name: 'Add custom goal' }))
    fireEvent.click(screen.getByRole('button', { name: 'Save goals' }))

    expect(screen.getByRole('alert')).toHaveTextContent(
      'Please enter a description and timeframe for every custom goal.',
    )
    expect(onSave).not.toHaveBeenCalled()
  })

  it('restores existing financial goals and tracks unchecked goals for deletion', async () => {
    const onSave = vi.fn().mockResolvedValue(undefined)
    render(
      <GoalsForm
        goals={[
          {
            id: 'goal-1',
            duration: 'short_term',
            goal_type: 'emergency_fund',
            name: 'Emergency Fund',
          },
        ]}
        onClose={vi.fn()}
        onSave={onSave}
      />,
    )

    const emergencyCheckbox = await screen.findByRole('checkbox', { name: 'Emergency Fund' })
    expect(emergencyCheckbox).toBeChecked()

    fireEvent.click(emergencyCheckbox)
    fireEvent.click(screen.getByRole('checkbox', { name: 'Retirement' }))
    fireEvent.click(screen.getByRole('button', { name: 'Save goals' }))

    await waitFor(() => {
      expect(onSave).toHaveBeenCalledWith({
        goalsToCreate: [{ duration: 'long_term', goal_type: 'retirement' }],
        goalIdsToDelete: ['goal-1'],
      })
    })
  })

  it('closes the form when Cancel is clicked', async () => {
    const onClose = vi.fn()
    const onSave = vi.fn()
    render(<GoalsForm goals={[]} onClose={onClose} onSave={onSave} />)

    fireEvent.click(await screen.findByRole('button', { name: 'Cancel' }))
    expect(onClose).toHaveBeenCalledTimes(1)
    expect(onSave).not.toHaveBeenCalled()
  })
})

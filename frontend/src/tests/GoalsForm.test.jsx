// AI assistance used; to identify frontend test scenarios, develop test assertions, tests were reviewed and validated locally
// Below 50% AI-generated
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import GoalsForm from '../components/client_profile/GoalsForm'
import { getGoalTypes } from '../services/GoalsApi'

vi.mock('../services/GoalsApi', () => ({
  getGoalTypes: vi.fn(),
}))

const GOAL_TYPES = [
  {
    code: 'emergency_fund',
    name: 'Emergency Fund',
    duration: 'Short-term',
    category: 'Cash Reserve',
  },
  {
    code: 'buy_home',
    name: 'Buy a Home',
    duration: 'Medium-term',
    category: 'Real Estate',
  },
  {
    code: 'retirement',
    name: 'Retirement',
    duration: 'Long-term',
    category: 'Core Target',
  },
]

describe('GoalsForm', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    getGoalTypes.mockResolvedValue(GOAL_TYPES)
  })

  it('loads and displays predefined goal options', async () => {
    render(
      <GoalsForm
        goals={[]}
        onClose={vi.fn()}
        onSave={vi.fn()}
      />,
    )

    expect(
      await screen.findByText('Emergency Fund'),
    ).toBeInTheDocument()

    expect(screen.getByText('Buy a Home')).toBeInTheDocument()
    expect(screen.getByText('Retirement')).toBeInTheDocument()

    expect(getGoalTypes).toHaveBeenCalled()
  })

 
  it('submits selected predefined goals', async () => {
    const onSave = vi.fn().mockResolvedValue(undefined)

    render(
      <GoalsForm
        goals={[]}
        onClose={vi.fn()}
        onSave={onSave}
      />,
    )

    fireEvent.click(
      await screen.findByRole('checkbox', {
        name: 'Emergency Fund',
      }),
    )

    fireEvent.click(
      screen.getByRole('checkbox', {
        name: 'Retirement',
      }),
    )

    fireEvent.click(
      screen.getByRole('button', { name: 'Save goals' }),
    )

    await waitFor(() => {
      expect(onSave).toHaveBeenCalledWith([
        {
          duration: 'Short-term',
          type: 'emergency_fund',
        },
        {
          duration: 'Long-term',
          type: 'retirement',
        },
      ])
    })
  })

  it('submits a custom financial goal', async () => {
    const onSave = vi.fn().mockResolvedValue(undefined)

    render(
      <GoalsForm
        goals={[]}
        onClose={vi.fn()}
        onSave={onSave}
      />,
    )

    fireEvent.click(
      await screen.findByRole('button', {
        name: 'Add custom goal',
      }),
    )

    fireEvent.change(
      screen.getByLabelText('Goal description'),
      {
        target: { value: 'Start a business' },
      },
    )

    fireEvent.change(
      screen.getByLabelText('Timeframe'),
      {
        target: { value: 'Long-term' },
      },
    )

    fireEvent.click(
      screen.getByRole('button', { name: 'Save goals' }),
    )

    await waitFor(() => {
      expect(onSave).toHaveBeenCalledWith([
        {
          duration: 'Long-term',
          type: 'other',
          name: 'Start a business',
        },
      ])
    })
  })

  it('prevents saving incomplete custom goals', async () => {
    const onSave = vi.fn()

    render(
      <GoalsForm
        goals={[]}
        onClose={vi.fn()}
        onSave={onSave}
      />,
    )

    fireEvent.click(
      await screen.findByRole('button', {
        name: 'Add custom goal',
      }),
    )

    fireEvent.click(
      screen.getByRole('button', { name: 'Save goals' }),
    )

    expect(screen.getByRole('alert')).toHaveTextContent(
      'Please enter a description and timeframe for every custom goal.',
    )

    expect(onSave).not.toHaveBeenCalled()
  })

  it('restores existing financial goals', async () => {
    render(
      <GoalsForm
        goals={[
          {
            id: 1,
            duration: 'Short-term',
            type: 'emergency_fund',
            name: 'Emergency Fund',
          },
        ]}
        onClose={vi.fn()}
        onSave={vi.fn()}
      />,
    )

    expect(
      await screen.findByRole('checkbox', {
        name: 'Emergency Fund',
      }),
    ).toBeChecked()
  })

  it('closes the form when Cancel is clicked', async () => {
    const onClose = vi.fn()
    const onSave = vi.fn()

    render(
      <GoalsForm
        goals={[]}
        onClose={onClose}
        onSave={onSave}
      />,
    )

    fireEvent.click(
      await screen.findByRole('button', {
        name: 'Cancel',
      }),
    )

    expect(onClose).toHaveBeenCalledTimes(1)
    expect(onSave).not.toHaveBeenCalled()
  })
})
// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import '@testing-library/jest-dom/vitest'
import ActionableIssuesCard from '../components/client_profile/ActionableIssuesCard'

const emergencyFund = {
  type: 'emergency_fund',
  title: 'Low Emergency Fund',
  status: 'needs_action',
  current_amount: 9000,
  target_amount: 18000,
  months_covered: 1.5,
  target_months: 3,
}

const highInterestDebt = {
  type: 'high_interest_debt',
  title: 'High-Interest Debt',
  status: 'high_priority',
  debt_id: 1,
  description: 'Credit card',
  balance: 10000,
  interest_rate: 19.99,
}

const positiveCashFlow = {
  type: 'cash_flow',
  title: 'Positive Monthly Cash Flow',
  status: 'healthy',
  monthly_income: 10300,
  monthly_expenses: 6000,
  monthly_cash_flow: 4300,
}

describe('ActionableIssuesCard', () => {
  afterEach(cleanup)

  it('displays the card heading and automated flags label', () => {
    render(<ActionableIssuesCard />)

    expect(screen.getByRole('heading', { name: 'Actionable Issues' })).toBeInTheDocument()

    expect(screen.getByText('Automated Flags')).toBeInTheDocument()
  })

  it('displays an empty state when no flags are available', () => {
    render(<ActionableIssuesCard issues={[]} />)

    expect(screen.getByText('No actionable issues available yet')).toBeInTheDocument()

    expect(
      screen.getByText('No flags have been generated from the available financial information.'),
    ).toBeInTheDocument()
  })

  it('displays the loading state', () => {
    render(<ActionableIssuesCard loading />)

    expect(screen.getByText('Loading actionable issues...')).toBeInTheDocument()

    expect(screen.queryByText('No actionable issues available yet')).not.toBeInTheDocument()
  })

  it('displays an error message', () => {
    render(<ActionableIssuesCard error="Unable to load actionable issues." />)

    expect(screen.getByRole('alert')).toHaveTextContent('Unable to load actionable issues.')
  })

  it('displays a low emergency fund warning', () => {
    render(<ActionableIssuesCard issues={[emergencyFund]} />)

    expect(screen.getByText('Low Emergency Fund')).toBeInTheDocument()
    expect(screen.getByText('Needs Action')).toBeInTheDocument()

    expect(screen.getByText('Current $9,000.00 · Target $18,000.00')).toBeInTheDocument()

    expect(screen.getByText('Savings cover 1.5 of 3 months of expenses.')).toBeInTheDocument()
  })

  it('displays a healthy emergency fund', () => {
    const healthyEmergencyFund = {
      ...emergencyFund,
      title: 'Emergency Fund on Target',
      status: 'healthy',
      current_amount: 18000,
      months_covered: 3,
    }

    render(<ActionableIssuesCard issues={[healthyEmergencyFund]} />)

    expect(screen.getByText('Emergency Fund on Target')).toBeInTheDocument()

    expect(screen.getByText('Healthy')).toBeInTheDocument()

    expect(screen.queryByText('Needs Action')).not.toBeInTheDocument()
  })

  it('displays a high-interest debt flag', () => {
    render(<ActionableIssuesCard issues={[highInterestDebt]} />)

    expect(screen.getByText('High-Interest Debt')).toBeInTheDocument()
    expect(screen.getByText('High Priority')).toBeInTheDocument()

    expect(screen.getByText('Credit card: $10,000.00 at 19.99%')).toBeInTheDocument()
  })

  it('displays positive monthly cash flow', () => {
    render(<ActionableIssuesCard issues={[positiveCashFlow]} />)

    expect(screen.getByText('Positive Monthly Cash Flow')).toBeInTheDocument()

    expect(screen.getByText('+$4,300.00/month')).toBeInTheDocument()
    expect(screen.getByText('Healthy')).toBeInTheDocument()

    expect(screen.getByText('Monthly income exceeds expenses.')).toBeInTheDocument()
  })

  it('displays negative monthly cash flow', () => {
    const negativeCashFlow = {
      ...positiveCashFlow,
      title: 'Negative Monthly Cash Flow',
      status: 'needs_action',
      monthly_income: 4000,
      monthly_cash_flow: -2000,
    }

    render(<ActionableIssuesCard issues={[negativeCashFlow]} />)

    expect(screen.getByText('Negative Monthly Cash Flow')).toBeInTheDocument()

    expect(screen.getByText('-$2,000.00/month')).toBeInTheDocument()
    expect(screen.getByText('Needs Action')).toBeInTheDocument()

    expect(screen.getByText('Monthly expenses exceed income.')).toBeInTheDocument()
  })

  it('displays balanced monthly cash flow', () => {
    const balancedCashFlow = {
      ...positiveCashFlow,
      title: 'Balanced Monthly Cash Flow',
      status: 'needs_action',
      monthly_income: 6000,
      monthly_cash_flow: 0,
    }

    render(<ActionableIssuesCard issues={[balancedCashFlow]} />)

    expect(screen.getByText('Balanced Monthly Cash Flow')).toBeInTheDocument()

    expect(screen.getByText('$0.00/month')).toBeInTheDocument()
    expect(screen.getByText('Needs Action')).toBeInTheDocument()

    expect(screen.getByText('Monthly income equals expenses.')).toBeInTheDocument()
  })

  it('displays multiple flags simultaneously', () => {
    render(<ActionableIssuesCard issues={[emergencyFund, highInterestDebt, positiveCashFlow]} />)

    expect(screen.getByText('Low Emergency Fund')).toBeInTheDocument()
    expect(screen.getByText('High-Interest Debt')).toBeInTheDocument()

    expect(screen.getByText('Positive Monthly Cash Flow')).toBeInTheDocument()

    expect(screen.getByText('Needs Action')).toBeInTheDocument()
    expect(screen.getByText('High Priority')).toBeInTheDocument()
    expect(screen.getByText('Healthy')).toBeInTheDocument()
  })

  it('updates the displayed status when financial flags change', () => {
    const { rerender } = render(<ActionableIssuesCard issues={[emergencyFund]} />)

    expect(screen.getByText('Needs Action')).toBeInTheDocument()

    rerender(
      <ActionableIssuesCard
        issues={[
          {
            ...emergencyFund,
            title: 'Emergency Fund on Target',
            status: 'healthy',
            current_amount: 30000,
            months_covered: 5,
          },
        ]}
      />,
    )

    expect(screen.getByText('Healthy')).toBeInTheDocument()

    expect(screen.queryByText('Needs Action')).not.toBeInTheDocument()
  })
})

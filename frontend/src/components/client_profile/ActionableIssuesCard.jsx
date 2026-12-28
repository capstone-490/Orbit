// Substantial AI assistance used; to improve component structure, and UI styling; implementation was manually reviewed and adapted
// Below 50% AI-generated
import { FiAlertCircle, FiAlertTriangle, FiCheckCircle, FiZap } from 'react-icons/fi'
import '../../styles/ActionableIssuesCard.css'

const STATUS_CONFIG = {
  needs_action: {
    label: 'Needs Action',
    icon: FiAlertCircle,
    className: 'warning',
  },
  high_priority: {
    label: 'High Priority',
    icon: FiAlertTriangle,
    className: 'danger',
  },
  healthy: {
    label: 'Healthy',
    icon: FiCheckCircle,
    className: 'healthy',
  },
}

function formatAmount(amount) {
  return Number(amount).toLocaleString('en-CA', {
    style: 'currency',
    currency: 'CAD',
  })
}

function getIssueDetails(issue) {
  switch (issue.type) {
    case 'emergency_fund':
      return {
        summary: `Current ${formatAmount(issue.current_amount)} · Target ${formatAmount(issue.target_amount)}`,
        description: `Savings cover ${issue.months_covered} of ${issue.target_months} months of expenses.`,
      }

    case 'high_interest_debt':
      return {
        summary: `${issue.description}: ${formatAmount(issue.balance)} at ${Number(issue.interest_rate)}%`,
      }

    case 'cash_flow': {
      const cashFlow = Number(issue.monthly_cash_flow)

      return {
        summary: `${cashFlow > 0 ? '+' : ''}${formatAmount(cashFlow)}/month`,
        description:
          cashFlow > 0
            ? 'Monthly income exceeds expenses.'
            : cashFlow < 0
              ? 'Monthly expenses exceed income.'
              : 'Monthly income equals expenses.',
      }
    }

    default:
      return {
        summary: '',
      }
  }
}

function ActionableIssuesCard({ issues = [], loading = false, error = '' }) {
  return (
    <section className="actionable-issues-card">
      <div className="actionable-issues-header">
        <div className="actionable-issues-title">
          <FiZap />
          <h3>Actionable Issues</h3>
        </div>

        <span className="actionable-issues-label">Automated Flags</span>
      </div>

      {loading ? (
        <div className="actionable-issues-loading">Loading actionable issues...</div>
      ) : error ? (
        <div className="actionable-issues-error" role="alert">
          {error}
        </div>
      ) : issues.length === 0 ? (
        <div className="actionable-issues-empty">
          <FiZap className="actionable-issues-empty-icon" />
          <h4>No actionable issues available yet</h4>
          <p>No flags have been generated from the available financial information.</p>
        </div>
      ) : (
        <div className="actionable-issues-list">
          {issues.map((issue) => {
            const config = STATUS_CONFIG[issue.status]

            if (!config) return null

            const StatusIcon = config.icon
            const details = getIssueDetails(issue)

            return (
              <div
                className={`actionable-issue-item ${config.className}`}
                key={`${issue.type}-${issue.debt_id ?? ''}`}
              >
                <StatusIcon className="actionable-issue-icon" />

                <div className="actionable-issue-content">
                  <h4>{issue.title}</h4>

                  <p className="actionable-issue-summary">{details.summary}</p>

                  {details.description && (
                    <p className="actionable-issue-description">{details.description}</p>
                  )}
                </div>

                <span className={`actionable-issue-status ${config.className}`}>
                  {config.label}
                </span>
              </div>
            )
          })}
        </div>
      )}
    </section>
  )
}

export default ActionableIssuesCard

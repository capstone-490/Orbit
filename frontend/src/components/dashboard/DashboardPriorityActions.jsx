// Substantial AI assistance used; verified with frontend tests.
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { TASK_PRIORITY_LABEL, TASK_STATUS_LABEL } from '../../constants/enums'
import '../../styles/DashboardPriorityActions.css'
import { getDueBadge } from '../../utils/dueBadge'

const STATUS_PILL_SLUG = {
  todo: 'pending',
  in_progress: 'in-progress',
  in_review: 'in-review',
  completed: 'completed',
  cancelled: 'cancelled',
  failed: 'cancelled',
}

// Urgent client follow-ups, shown in their own dashboard card so they are
// kept separate from the advisor's tasks.
function DashboardPriorityActions({ actions, total, loading, error, onRetry, onComplete }) {
  const [completingIds, setCompletingIds] = useState(() => new Set())
  const [completeError, setCompleteError] = useState('')

  const handleComplete = async (taskId) => {
    setCompletingIds((current) => new Set(current).add(taskId))
    setCompleteError('')
    try {
      await onComplete(taskId)
    } catch (err) {
      console.error('Failed to complete follow-up:', err)
      setCompleteError('Could not update follow-up. Please try again.')
    } finally {
      setCompletingIds((current) => {
        const next = new Set(current)
        next.delete(taskId)
        return next
      })
    }
  }

  const renderBody = () => {
    if (loading) {
      return (
        <p className="urgent-followups-message" role="status">
          Loading urgent follow-ups…
        </p>
      )
    }

    if (error) {
      return (
        <div className="urgent-followups-error" role="alert">
          <span>{error}</span>
          <button type="button" className="urgent-followups-retry" onClick={onRetry}>
            Try again
          </button>
        </div>
      )
    }

    if (actions.length === 0) {
      return (
        <p className="urgent-followups-message">No urgent follow-ups. You&apos;re all caught up.</p>
      )
    }

    return (
      <ul className="urgent-followups-list">
        {actions.map((action) => {
          const badge = getDueBadge(action)
          const priorityLabel = TASK_PRIORITY_LABEL[action.priority] ?? action.priority
          const statusLabel = TASK_STATUS_LABEL[action.task_status] ?? action.task_status
          const statusSlug = STATUS_PILL_SLUG[action.task_status] ?? action.task_status

          return (
            <li key={action.task_id} className={`urgent-followup-item tone-${badge.tone}`}>
              <input
                type="checkbox"
                className="urgent-followup-checkbox"
                aria-label={`Mark "${action.title}" as completed`}
                checked={false}
                disabled={completingIds.has(action.task_id)}
                onChange={() => void handleComplete(action.task_id)}
              />
              <div className="urgent-followup-details">
                <span className="urgent-followup-title">{action.title}</span>
                <span className="urgent-followup-meta">
                  {action.client_name} · {action.urgency_reason}
                </span>
                <div className="urgent-followup-pills">
                  <span className={`followup-pill priority-${action.priority?.toLowerCase()}`}>
                    {priorityLabel}
                  </span>
                  <span className={`followup-pill status-${statusSlug}`}>{statusLabel}</span>
                </div>
              </div>
              <span className={`urgent-followup-badge tone-${badge.tone}`}>{badge.label}</span>
            </li>
          )
        })}
      </ul>
    )
  }

  return (
    <section className="urgent-followups" aria-labelledby="urgent-followups-title">
      <div className="urgent-followups-header">
        <div>
          <h2 id="urgent-followups-title" className="urgent-followups-title">
            Urgent Follow-Ups
          </h2>
          <p className="urgent-followups-subtitle">Client follow-ups that need attention first</p>
        </div>
        {!loading && !error && total > 0 && (
          <Link className="urgent-followups-link" to="/follow-ups">
            View all follow-ups ({total})
          </Link>
        )}
      </div>
      <hr className="urgent-followups-divider" />
      {completeError && (
        <p className="urgent-followups-error" role="alert">
          {completeError}
        </p>
      )}
      {renderBody()}
    </section>
  )
}

export default DashboardPriorityActions

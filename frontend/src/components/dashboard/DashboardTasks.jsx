import { useState } from 'react'
import { FiCheckCircle } from 'react-icons/fi'
import { Link } from 'react-router-dom'
import { updateTask } from '../../api/tasks'
import { awareIsoToDateInput, isTerminalTaskStatus, TASK_STATUSES } from '../../constants/enums'
import '../../styles/DashboardTasks.css'

const STATUS_CSS_SLUG = {
  todo: 'to_do',
  in_progress: 'in_progress',
  in_review: 'in_review',
  completed: 'completed',
}

const GENERAL_STATUS_LABEL = Object.fromEntries(TASK_STATUSES.map((s) => [s.value, s.label]))

function getLocalDateKey(date) {
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

function parseDueDate(dueAt) {
  const dateKey = awareIsoToDateInput(dueAt)
  if (!dateKey) return null
  const parsed = new Date(`${dateKey}T00:00:00`)
  return Number.isNaN(parsed.getTime()) ? null : parsed
}

function isTaskOverdue(task) {
  if (isTerminalTaskStatus(task.task_status)) return false
  const dueDate = parseDueDate(task.due_at)
  return dueDate !== null && getLocalDateKey(dueDate) < getLocalDateKey(new Date())
}

function formatDueDate(dueAt) {
  const date = parseDueDate(dueAt)
  if (!date) return ''

  const today = new Date()
  if (getLocalDateKey(date) === getLocalDateKey(today)) return 'TODAY'

  const tomorrow = new Date(today)
  tomorrow.setDate(today.getDate() + 1)
  if (getLocalDateKey(date) === getLocalDateKey(tomorrow)) return 'TOMORROW'

  return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' }).toUpperCase()
}

function DashboardTasks({ priorityTasks, onTaskUpdated, onTasksReload }) {
  const [updatingTaskIds, setUpdatingTaskIds] = useState(() => new Set())
  const [updateError, setUpdateError] = useState('')

  const handleCheckboxChange = async (task, checked) => {
    setUpdatingTaskIds((current) => new Set(current).add(task.id))
    setUpdateError('')

    try {
      const updated = await updateTask(task.id, {
        task_status: checked ? 'completed' : 'todo',
        expected_version: task.version,
      })
      onTaskUpdated?.(updated)
    } catch (error) {
      if (error.status === 409) {
        setUpdateError('Task changed in another session. Refreshing...')
        await onTasksReload?.()
      } else {
        setUpdateError(error.message || 'Could not update task. Please try again.')
      }
    } finally {
      setUpdatingTaskIds((current) => {
        const next = new Set(current)
        next.delete(task.id)
        return next
      })
    }
  }

  const openTasks = priorityTasks.filter((item) => !isTerminalTaskStatus(item.task_status))

  return (
    <div className="dashboard-tasks">
      <div className="section-header">
        <div className="priority-task-heading">
          <FiCheckCircle className="priority-task-icon" />
          <span className="priority-task-title">Priority Tasks</span>
        </div>

        <Link className="all-tasks-link" to="/tasks">
          View All ({priorityTasks.length}) Tasks
        </Link>
      </div>

      <hr className="task-divider" />

      {updateError && <p role="alert">{updateError}</p>}

      {openTasks.length === 0 ? (
        <p className="tasks-empty">No open tasks.</p>
      ) : (
        openTasks.slice(0, 3).map((item) => {
          const overdue = isTaskOverdue(item)
          const statusLabel = GENERAL_STATUS_LABEL[item.task_status] ?? item.task_status
          const statusSlug = STATUS_CSS_SLUG[item.task_status] ?? item.task_status
          const dueLabel = formatDueDate(item.due_at)

          return (
            <div key={item.id} className={`task-item${overdue ? ' overdue' : ''}`}>
              <input
                type="checkbox"
                className="task-checkbox"
                aria-label={`Complete ${item.title}`}
                checked={item.task_status === 'completed'}
                disabled={updatingTaskIds.has(item.id)}
                onChange={(event) => void handleCheckboxChange(item, event.target.checked)}
              />
              <div className="task-details">
                <span className="task-title">{item.title}</span>
                <span className="task-client">
                  {item.client_display_name || 'No client assigned'}
                </span>
                <span className={`task-status status-${statusSlug}`}>{statusLabel}</span>
              </div>
              {dueLabel && (
                <span className={`task-due-date${overdue ? ' overdue' : ''}`}>
                  {overdue ? `OVERDUE · ${dueLabel}` : dueLabel}
                </span>
              )}
            </div>
          )
        })
      )}
    </div>
  )
}

export default DashboardTasks

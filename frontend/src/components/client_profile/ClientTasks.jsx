import { useCallback, useEffect, useState } from 'react'
import { listMeetings } from '../../api/meetings'
import { createTask, deleteTask, listTasks, updateTask } from '../../api/tasks'
import {
  awareIsoToDateInput,
  dateInputToAwareIso,
  FOLLOW_UP_STATUSES,
  isTerminalTaskStatus,
  ONBOARDING_STAGES,
  TASK_PRIORITIES,
  TASK_PRIORITY_LABEL,
  TASK_STATUSES,
} from '../../constants/enums'

const TASK_FILTERS = [
  { value: 'all', label: 'All' },
  { value: 'presentations', label: 'Presentations' },
  { value: 'follow_ups', label: 'Follow-ups' },
  { value: 'completed', label: 'Completed' },
]

export default function ClientTasks({ client, clientId }) {
  const [tasks, setTasks] = useState([])
  const [meetings, setMeetings] = useState([])
  const [selectedFilter, setSelectedFilter] = useState('all')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [busyIds, setBusyIds] = useState(() => new Set())
  const [reloadTick, setReloadTick] = useState(0)

  const [title, setTitle] = useState('')
  const [taskType, setTaskType] = useState('general')
  const [priority, setPriority] = useState('medium')
  const [onboardingStage, setOnboardingStage] = useState(() => client.onboarding_stage ?? '')
  const [dueDate, setDueDate] = useState('')
  const [meetingId, setMeetingId] = useState('')
  const [creating, setCreating] = useState(false)
  const [createError, setCreateError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    listTasks({ client_id: clientId, limit: 100, signal: controller.signal })
      .then((data) => {
        setTasks(data)
        setError('')
      })
      .catch((err) => {
        if (err.name === 'AbortError') return
        setError(err.message || 'Unable to load client tasks.')
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })

    listMeetings({ client_id: clientId, limit: 100, signal: controller.signal })
      .then((data) => setMeetings(Array.isArray(data) ? data : []))
      .catch((err) => {
        if (err.name !== 'AbortError') setError(err.message || 'Unable to load meetings.')
      })
    return () => controller.abort()
  }, [clientId, reloadTick])

  const triggerReload = useCallback(() => setReloadTick((n) => n + 1), [])

  const handleCreate = async (event) => {
    event.preventDefault()
    setCreateError('')

    const cleanTitle = title.trim()
    if (!cleanTitle) {
      setCreateError('Task title is required.')
      return
    }

    const dueAt = dueDate ? dateInputToAwareIso(dueDate) : null
    const resolvedStage = onboardingStage || client.onboarding_stage || null

    if (taskType === 'follow_up') {
      if (!dueAt) {
        setCreateError('Follow-up tasks require a due date.')
        return
      }
      if (!resolvedStage) {
        setCreateError('Follow-up tasks require a planning stage.')
        return
      }
    }

    setCreating(true)
    try {
      const created = await createTask({
        title: cleanTitle,
        task_type: taskType,
        client_id: clientId,
        priority,
        onboarding_stage: resolvedStage,
        due_at: dueAt,
        meeting_id: meetingId || null,
        task_status: 'todo',
      })
      setTasks((prev) => [created, ...prev])
      setTitle('')
      setDueDate('')
      setMeetingId('')
    } catch (err) {
      setCreateError(err.message || 'Unable to create task.')
    } finally {
      setCreating(false)
    }
  }

  const handleStatusChange = async (task, nextStatus) => {
    setBusyIds((prev) => new Set(prev).add(task.id))
    setError('')
    try {
      const updated = await updateTask(task.id, {
        task_status: nextStatus,
        expected_version: task.version,
      })
      setTasks((prev) => prev.map((t) => (t.id === task.id ? { ...t, ...updated } : t)))
    } catch (err) {
      if (err.status === 409) {
        setError('Task was modified elsewhere. Refreshed to latest version.')
        triggerReload()
      } else {
        setError(err.message || 'Unable to update task.')
      }
    } finally {
      setBusyIds((prev) => {
        const next = new Set(prev)
        next.delete(task.id)
        return next
      })
    }
  }

  const handleMeetingChange = async (task, nextMeetingId) => {
    setBusyIds((prev) => new Set(prev).add(task.id))
    setError('')
    try {
      const updated = await updateTask(task.id, {
        meeting_id: nextMeetingId || null,
        expected_version: task.version,
      })
      setTasks((prev) => prev.map((t) => (t.id === task.id ? { ...t, ...updated } : t)))
    } catch (err) {
      if (err.status === 409) {
        setError('Task was modified elsewhere. Refreshed to latest version.')
        triggerReload()
      } else {
        setError(err.message || 'Unable to update task meeting.')
      }
    } finally {
      setBusyIds((prev) => {
        const next = new Set(prev)
        next.delete(task.id)
        return next
      })
    }
  }

  const handleDelete = async (taskId) => {
    setBusyIds((prev) => new Set(prev).add(taskId))
    setError('')
    try {
      await deleteTask(taskId)
      setTasks((prev) => prev.filter((t) => t.id !== taskId))
    } catch (err) {
      setError(err.message || 'Unable to delete task.')
    } finally {
      setBusyIds((prev) => {
        const next = new Set(prev)
        next.delete(taskId)
        return next
      })
    }
  }

  const activeCount = tasks.filter((task) => !isTerminalTaskStatus(task.task_status)).length
  const visibleTasks = tasks.filter((task) => {
    if (selectedFilter === 'presentations') return task.category === 'presentations'
    if (selectedFilter === 'follow_ups')
      return task.task_type === 'follow_up' || task.category === 'follow_ups'
    if (selectedFilter === 'completed') return task.task_status === 'completed'
    return true
  })
  const clientEmail = typeof client.email === 'string' ? client.email.trim() : ''
  const meetingTitleById = new Map(meetings.map((meeting) => [meeting.id, meeting.title]))
  const upcomingMeetings = meetings.filter(
    (meeting) =>
      ['scheduled', 'rescheduled'].includes(meeting.completion_status) &&
      new Date(meeting.scheduled_at) > new Date(),
  )

  return (
    <section aria-labelledby="client-tasks-heading">
      <header className="client-tasks-header">
        <h2 id="client-tasks-heading">Client Tasks &amp; Follow-Ups</h2>
        <p role="status">
          {activeCount} active {activeCount === 1 ? 'task' : 'tasks'}
        </p>
        {clientEmail && (
          <a className="client-tasks-email" href={`mailto:${clientEmail}`}>
            Send Email
          </a>
        )}
      </header>

      <fieldset className="client-task-filters">
        <legend>Filter client tasks</legend>
        {TASK_FILTERS.map(({ value, label }) => (
          <button
            type="button"
            className="client-task-filter"
            aria-pressed={selectedFilter === value}
            key={value}
            onClick={() => setSelectedFilter(value)}
          >
            {label}
          </button>
        ))}
      </fieldset>

      <form className="client-inline-form" onSubmit={(e) => void handleCreate(e)}>
        <div className="client-form-grid">
          <label className="client-form-full">
            Title *
            <input
              type="text"
              required
              maxLength={2000}
              placeholder="Prepare portfolio rebalancing summary..."
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
          </label>
          <label>
            Type
            <select value={taskType} onChange={(e) => setTaskType(e.target.value)}>
              <option value="general">General Task</option>
              <option value="follow_up">Follow-Up</option>
            </select>
          </label>
          <label>
            Priority
            <select value={priority} onChange={(e) => setPriority(e.target.value)}>
              {TASK_PRIORITIES.map(({ value, label }) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label>
            Due Date {taskType === 'follow_up' ? '*' : '(Optional)'}
            <input
              type="date"
              required={taskType === 'follow_up'}
              value={dueDate}
              onChange={(e) => setDueDate(e.target.value)}
            />
          </label>
          <label>
            Meeting (Optional)
            <select value={meetingId} onChange={(e) => setMeetingId(e.target.value)}>
              <option value="">No meeting</option>
              {upcomingMeetings.map((meeting) => (
                <option key={meeting.id} value={meeting.id}>
                  {meeting.title}
                </option>
              ))}
            </select>
          </label>
          {taskType === 'follow_up' && (
            <label>
              Planning Stage *
              <select
                required
                value={onboardingStage}
                onChange={(e) => setOnboardingStage(e.target.value)}
              >
                <option value="">Select stage</option>
                {ONBOARDING_STAGES.map(({ value, label }) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>

        {createError && (
          <p className="clients-error" role="alert">
            {createError}
          </p>
        )}

        <button type="submit" className="client-save-button" disabled={creating}>
          {creating ? 'Adding...' : '+ Add Task'}
        </button>
      </form>

      {error && (
        <p className="clients-error" role="alert">
          {error}
        </p>
      )}

      {loading ? (
        <p role="status">Loading tasks...</p>
      ) : tasks.length === 0 ? (
        <p className="client-profile-empty">No tasks assigned to this client yet.</p>
      ) : visibleTasks.length === 0 ? (
        <p className="client-profile-empty">No tasks in this category.</p>
      ) : (
        <ul className="client-sublist">
          {visibleTasks.map((task) => {
            const statusOptions =
              task.task_type === 'follow_up' ? FOLLOW_UP_STATUSES : TASK_STATUSES
            const dueLabel = awareIsoToDateInput(task.due_at) || 'No due date'
            const isBusy = busyIds.has(task.id)
            const meetingTitle = task.meeting_id ? meetingTitleById.get(task.meeting_id) : null

            return (
              <li key={task.id} className="client-sublist-item">
                <div>
                  <strong>{task.title}</strong>
                  <small>
                    {task.task_type === 'follow_up' ? 'Follow-Up' : 'Task'} ·{' '}
                    {TASK_PRIORITY_LABEL[task.priority] ?? task.priority} · Due {dueLabel}
                  </small>
                  {meetingTitle && <small>Meeting: {meetingTitle}</small>}
                </div>
                <div className="client-sublist-actions">
                  <select
                    aria-label={`Meeting for ${task.title}`}
                    value={task.meeting_id ?? ''}
                    disabled={isBusy}
                    onChange={(e) => void handleMeetingChange(task, e.target.value)}
                  >
                    <option value="">No meeting</option>
                    {upcomingMeetings.map((meeting) => (
                      <option key={meeting.id} value={meeting.id}>
                        {meeting.title}
                      </option>
                    ))}
                  </select>
                  <select
                    aria-label={`Status for ${task.title}`}
                    value={task.task_status}
                    disabled={isBusy}
                    onChange={(e) => void handleStatusChange(task, e.target.value)}
                  >
                    {statusOptions.map(({ value, label }) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    className="client-cancel-button"
                    disabled={isBusy}
                    onClick={() => void handleDelete(task.id)}
                  >
                    Delete
                  </button>
                </div>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}

import { useEffect, useMemo, useState } from 'react'
import { API_BASE_URL, getCurrentAdvisor, withAuthCredentials } from '../../services/AuthApi'
import './ClientTask.css'

const filters = ['All', 'Presentations', 'Follow-ups', 'Completed']
const priorities = ['Low', 'Medium', 'High']
const taskCategories = ['Presentations', 'Follow-ups']

function isComplete(item) {
  return item.status === 'COMPLETED' || item.status === 'Completed' || item.status === 'Cancelled'
}

function displayStatus(status) {
  return (
    {
      TO_DO: 'To do',
      IN_PROGRESS: 'In progress',
      IN_REVIEW: 'In review',
      COMPLETED: 'Completed',
      Pending: 'Pending',
      'In Progress': 'In progress',
      Completed: 'Completed',
      Cancelled: 'Cancelled',
    }[status] || status
  )
}

function displayDate(value) {
  if (!value) return 'No due date'
  return new Date(`${value.slice(0, 10)}T00:00:00`).toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  })
}

function ClientTask({ client, clientId }) {
  const [tasks, setTasks] = useState([])
  const [followUps, setFollowUps] = useState([])
  const [selectedFilter, setSelectedFilter] = useState('All')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [actionError, setActionError] = useState('')
  const [isAddTaskOpen, setIsAddTaskOpen] = useState(false)
  const [isSavingTask, setIsSavingTask] = useState(false)
  const [taskForm, setTaskForm] = useState({
    taskTitle: '',
    dueDate: '',
    category: 'Presentations',
    priority: 'Medium',
  })

  useEffect(() => {
    let active = true
    const controller = new AbortController()

    setTasks([])
    setFollowUps([])
    setLoading(true)
    setError('')
    setActionError('')

    async function loadClientTasks() {
      try {
        const advisor = await getCurrentAdvisor()
        if (!active) return
        if (!Number.isSafeInteger(advisor.id) || advisor.id <= 0) {
          throw new Error('Unable to identify the signed-in advisor.')
        }

        const requestOptions = withAuthCredentials({ signal: controller.signal })
        const [taskResponse, followUpResponse] = await Promise.all([
          fetch(
            `${API_BASE_URL}/advisors/${advisor.id}/tasks?client_id=${clientId}`,
            requestOptions,
          ),
          fetch(`${API_BASE_URL}/follow-ups?client_id=${clientId}`, requestOptions),
        ])

        if (!taskResponse.ok) throw new Error('Unable to load this client’s tasks.')
        if (!followUpResponse.ok) throw new Error('Unable to load this client’s follow-ups.')

        const [taskData, followUpData] = await Promise.all([
          taskResponse.json(),
          followUpResponse.json(),
        ])
        if (!Array.isArray(taskData) || !Array.isArray(followUpData)) {
          throw new Error('The client’s tasks could not be loaded.')
        }

        if (active) {
          setTasks(taskData)
          setFollowUps(followUpData)
        }
      } catch (loadError) {
        if (active) {
          setError(
            loadError instanceof Error ? loadError.message : 'Unable to load this client’s tasks.',
          )
        }
      } finally {
        if (active) setLoading(false)
      }
    }

    void loadClientTasks()
    return () => {
      active = false
      controller.abort()
    }
  }, [clientId])

  const profileItems = useMemo(
    () => [
      ...tasks.map((task) => ({
        id: `task-${task.id}`,
        recordId: task.id,
        recordType: 'task',
        title: task.taskTitle,
        category: task.category || 'Presentations',
        priority: task.priority || 'Medium',
        status: task.status,
        dueDate: task.dueDate,
      })),
      ...followUps.map((followUp) => ({
        id: `follow-up-${followUp.id}`,
        recordId: followUp.id,
        recordType: 'follow-up',
        title: followUp.reason,
        category: 'Follow-ups',
        priority: followUp.priority || 'Medium',
        status: followUp.status,
        dueDate: followUp.due_date,
      })),
    ],
    [followUps, tasks],
  )

  const visibleItems = profileItems.filter((item) => {
    if (selectedFilter === 'Completed')
      return item.status === 'COMPLETED' || item.status === 'Completed'
    if (selectedFilter !== 'All') return item.category === selectedFilter
    return true
  })
  const activeCount = profileItems.filter((item) => !isComplete(item)).length
  const clientEmail = typeof client.email === 'string' ? client.email.trim() : ''

  async function completeItem(item) {
    setActionError('')
    const url =
      item.recordType === 'task'
        ? `${API_BASE_URL}/advisors/tasks/${item.recordId}`
        : `${API_BASE_URL}/follow-ups/${item.recordId}/status`
    const body = item.recordType === 'task' ? { status: 'COMPLETED' } : { status: 'Completed' }

    try {
      const response = await fetch(
        url,
        withAuthCredentials({
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body),
        }),
      )
      if (!response.ok) throw new Error('Unable to complete this task. Please try again.')

      if (item.recordType === 'task') {
        setTasks((current) =>
          current.map((task) =>
            task.id === item.recordId ? { ...task, status: 'COMPLETED' } : task,
          ),
        )
      } else {
        setFollowUps((current) =>
          current.map((followUp) =>
            followUp.id === item.recordId ? { ...followUp, status: 'Completed' } : followUp,
          ),
        )
      }
    } catch (completeError) {
      setActionError(
        completeError instanceof Error
          ? completeError.message
          : 'Unable to complete this task. Please try again.',
      )
    }
  }

  async function addTask(event) {
    event.preventDefault()
    setActionError('')
    setIsSavingTask(true)

    try {
      const advisor = await getCurrentAdvisor()
      const response = await fetch(
        `${API_BASE_URL}/advisors/${advisor.id}/tasks`,
        withAuthCredentials({
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            ...taskForm,
            taskTitle: taskForm.taskTitle.trim(),
            dueDate: taskForm.dueDate,
            clientId: Number(clientId),
          }),
        }),
      )
      if (!response.ok) {
        const details = await response.json().catch(() => ({}))
        throw new Error(
          typeof details.detail === 'string' ? details.detail : 'Unable to add this task.',
        )
      }

      const createdTask = await response.json()
      setTasks((current) => [...current, createdTask])
      setTaskForm({
        taskTitle: '',
        dueDate: '',
        category: 'Presentations',
        priority: 'Medium',
      })
      setIsAddTaskOpen(false)
    } catch (saveError) {
      setActionError(saveError instanceof Error ? saveError.message : 'Unable to add this task.')
    } finally {
      setIsSavingTask(false)
    }
  }

  if (loading) {
    return (
      <section className="client-task-section" aria-label="Client tasks" aria-busy="true">
        <p role="status" aria-live="polite">
          Loading client tasks...
        </p>
      </section>
    )
  }

  if (error) {
    return (
      <section className="client-task-section" aria-label="Client tasks">
        <p className="client-task-error" role="alert">
          {error}
        </p>
      </section>
    )
  }

  return (
    <section className="client-task-section" aria-label="Client tasks">
      <header className="client-task-header">
        <div>
          <p className="client-task-eyebrow">Stay on top of the details</p>
          <h2 id="client-task-title">Tasks &amp; follow-ups</h2>
          <p className="client-task-description">
            Keep track of what needs attention for {client.name}.
          </p>
        </div>
        <span className="client-task-count" role="status" aria-live="polite">
          <strong>{activeCount}</strong> active {activeCount === 1 ? 'task' : 'tasks'}
        </span>
      </header>

      <div className="client-task-toolbar">
        <fieldset className="client-task-filters">
          <legend className="client-task-filter-legend">Filter client tasks</legend>
          {filters.map((filter) => (
            <button
              type="button"
              key={filter}
              className={selectedFilter === filter ? 'is-selected' : ''}
              aria-pressed={selectedFilter === filter}
              onClick={() => setSelectedFilter(filter)}
            >
              {filter}
            </button>
          ))}
        </fieldset>
        <div className="client-task-actions">
          {clientEmail && (
            <a className="client-task-email" href={`mailto:${clientEmail}`}>
              Send Email
            </a>
          )}
          <button
            type="button"
            className="client-task-add"
            onClick={() => {
              setActionError('')
              setIsAddTaskOpen(true)
            }}
          >
            + Add Task
          </button>
        </div>
      </div>

      {actionError && (
        <p className="client-task-error" role="alert">
          {actionError}
        </p>
      )}

      {isAddTaskOpen && (
        <div className="client-task-modal-backdrop">
          <section
            className="client-task-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="client-task-modal-title"
            onKeyDown={(event) => {
              if (event.key === 'Escape' && !isSavingTask) setIsAddTaskOpen(false)
            }}
          >
            <h2 id="client-task-modal-title">Add Task for {client.name}</h2>
            <form onSubmit={addTask}>
              <label>
                Task title
                <input
                  required
                  maxLength={255}
                  autoFocus
                  value={taskForm.taskTitle}
                  onChange={(event) =>
                    setTaskForm((current) => ({ ...current, taskTitle: event.target.value }))
                  }
                />
              </label>
              <label>
                Category
                <select
                  value={taskForm.category}
                  onChange={(event) =>
                    setTaskForm((current) => ({ ...current, category: event.target.value }))
                  }
                >
                  {taskCategories.map((category) => (
                    <option key={category}>{category}</option>
                  ))}
                </select>
              </label>
              <label>
                Priority
                <select
                  value={taskForm.priority}
                  onChange={(event) =>
                    setTaskForm((current) => ({ ...current, priority: event.target.value }))
                  }
                >
                  {priorities.map((priority) => (
                    <option key={priority}>{priority}</option>
                  ))}
                </select>
              </label>
              <label>
                Due date
                <input
                  required
                  type="date"
                  value={taskForm.dueDate}
                  onChange={(event) =>
                    setTaskForm((current) => ({ ...current, dueDate: event.target.value }))
                  }
                />
              </label>
              <div className="client-task-modal-actions">
                <button
                  type="button"
                  disabled={isSavingTask}
                  onClick={() => setIsAddTaskOpen(false)}
                >
                  Cancel
                </button>
                <button type="submit" disabled={isSavingTask}>
                  {isSavingTask ? 'Adding...' : 'Add Task'}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}

      {visibleItems.length ? (
        <ul className="client-task-list" aria-label="Tasks and follow-ups">
          {visibleItems.map((item) => (
            <li className="client-task-card" key={item.id}>
              <div className="client-task-card-heading">
                <div>
                  <span className="client-task-category">{item.category}</span>
                  <h3>{item.title}</h3>
                </div>
                <span className={`client-task-priority priority-${item.priority.toLowerCase()}`}>
                  {item.priority}
                </span>
              </div>
              <div className="client-task-metadata">
                <span
                  className={`client-task-status status-${item.status.toLowerCase().replace(/[\s_]/g, '-')}`}
                >
                  {displayStatus(item.status)}
                </span>
                {item.dueDate ? (
                  <time dateTime={item.dueDate}>Due {displayDate(item.dueDate)}</time>
                ) : (
                  <span>No due date</span>
                )}
              </div>
              {!isComplete(item) && (
                <button
                  type="button"
                  className="client-task-complete"
                  aria-label={`Complete ${item.title}`}
                  onClick={() => void completeItem(item)}
                >
                  Complete
                </button>
              )}
            </li>
          ))}
        </ul>
      ) : (
        <p className="client-task-empty" role="status">
          No tasks in this category.
        </p>
      )}
    </section>
  )
}

export default ClientTask

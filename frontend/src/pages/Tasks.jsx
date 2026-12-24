import { useCallback, useEffect, useMemo, useState } from 'react'
import { listClients } from '../api/clients'
import { listMeetings } from '../api/meetings'
import { createTask, listTasks, updateTask } from '../api/tasks'
import {
  awareIsoToDateInput,
  dateInputToAwareIso,
  TASK_PRIORITIES,
  TASK_STATUSES,
} from '../constants/enums'
import '../styles/Tasks.css'

const STATUS_CSS_SLUG = {
  todo: 'to_do',
  in_progress: 'in_progress',
  in_review: 'in_review',
  completed: 'completed',
}

function formatDueDate(dueAt) {
  const dateKey = awareIsoToDateInput(dueAt)
  if (!dateKey) return 'date not set'
  const parsed = new Date(`${dateKey}T00:00:00`)
  if (Number.isNaN(parsed.getTime())) return 'date not set'
  return parsed.toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  })
}

export function TasksList({
  clients = [],
  meetings = [],
  tasks,
  isLoading,
  error,
  clientsError = '',
  isClientsLoading = false,
  updateError = '',
  createError = '',
  isCreatingTask = false,
  updatingTaskIds = new Set(),
  onStatusChange,
  onCreateTask,
}) {
  const [search, setSearch] = useState('')
  const [selectedClientId, setSelectedClientId] = useState('all')
  const [isAddTaskOpen, setIsAddTaskOpen] = useState(false)
  const [newTaskTitle, setNewTaskTitle] = useState('')
  const [newTaskDueDate, setNewTaskDueDate] = useState('')
  const [newTaskPriority, setNewTaskPriority] = useState('medium')
  const [newTaskClientId, setNewTaskClientId] = useState('')
  const [newTaskMeetingId, setNewTaskMeetingId] = useState('')
  const [draggedTaskId, setDraggedTaskId] = useState(null)
  const [dropTargetStatus, setDropTargetStatus] = useState(null)

  const clientNameById = useMemo(
    () => new Map(clients.map((c) => [c.id, c.display_name])),
    [clients],
  )
  const meetingTitleById = useMemo(
    () => new Map(meetings.map((meeting) => [meeting.id, meeting.title])),
    [meetings],
  )
  const upcomingMeetings = meetings.filter(
    (meeting) =>
      meeting.client_id === newTaskClientId &&
      ['scheduled', 'rescheduled'].includes(meeting.completion_status) &&
      new Date(meeting.scheduled_at) > new Date(),
  )

  const searchTerm = search.trim().toLowerCase()
  const filteredTasks = tasks.filter((task) => {
    const clientName =
      task.client_display_name || (task.client_id ? clientNameById.get(task.client_id) : '') || ''
    const matchesSearch =
      !searchTerm ||
      [task.title, clientName].some((value) => value?.toLowerCase().includes(searchTerm))
    const matchesClient = selectedClientId === 'all' || task.client_id === selectedClientId
    return matchesSearch && matchesClient
  })

  const activeTaskCount = filteredTasks.filter(
    (task) => task.task_status !== 'completed' && task.task_status !== 'cancelled',
  ).length

  const handleCreateTask = async (event) => {
    event.preventDefault()
    const created = await onCreateTask?.({
      title: newTaskTitle.trim(),
      dueDate: newTaskDueDate,
      priority: newTaskPriority,
      clientId: newTaskClientId || null,
      meetingId: newTaskMeetingId || null,
    })

    if (created) {
      setIsAddTaskOpen(false)
      setNewTaskTitle('')
      setNewTaskDueDate('')
      setNewTaskPriority('medium')
      setNewTaskClientId('')
      setNewTaskMeetingId('')
    }
  }

  return (
    <main className="tasks-page">
      <div className="tasks-toolbar">
        <span className="tasks-count">{activeTaskCount} Active Tasks</span>
        <div className="tasks-filter-controls">
          <button
            className="add-task-button"
            type="button"
            aria-label="Add a new task"
            onClick={() => setIsAddTaskOpen(true)}
          >
            + Add Task
          </button>
          <label className="filter-assigned">
            <span className="tasks-visually-hidden">Filter tasks by client</span>
            <select
              className="clients-filter-select"
              value={selectedClientId}
              disabled={isClientsLoading || clients.length === 0}
              onChange={(event) => setSelectedClientId(event.target.value)}
            >
              <option value="all">All Clients</option>
              {clients.map((client) => (
                <option key={client.id} value={client.id}>
                  {client.display_name}
                </option>
              ))}
            </select>
          </label>
          <label className="tasks-search">
            <span className="tasks-visually-hidden">Search tasks</span>
            <input
              type="search"
              placeholder="Search tasks..."
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </label>
        </div>
      </div>

      {isAddTaskOpen && (
        <div className="task-modal-backdrop">
          <section
            className="task-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="add-task-title"
          >
            <h2 id="add-task-title">Add Task</h2>
            <form onSubmit={(e) => void handleCreateTask(e)}>
              <label className="task-form-field">
                <span>Task title</span>
                <input
                  required
                  maxLength={2000}
                  value={newTaskTitle}
                  onChange={(event) => setNewTaskTitle(event.target.value)}
                />
              </label>
              <label className="task-form-field">
                <span>Due date (optional)</span>
                <input
                  type="date"
                  value={newTaskDueDate}
                  onChange={(event) => setNewTaskDueDate(event.target.value)}
                />
              </label>
              <label className="task-form-field">
                <span>Priority</span>
                <select
                  value={newTaskPriority}
                  onChange={(event) => setNewTaskPriority(event.target.value)}
                >
                  {TASK_PRIORITIES.map(({ value, label }) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="task-form-field">
                <span>Client (optional)</span>
                <select
                  value={newTaskClientId}
                  disabled={isClientsLoading || clients.length === 0}
                  onChange={(event) => {
                    setNewTaskClientId(event.target.value)
                    setNewTaskMeetingId('')
                  }}
                >
                  <option value="">No client assigned</option>
                  {clients.map((client) => (
                    <option key={client.id} value={client.id}>
                      {client.display_name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="task-form-field">
                <span>Meeting (optional)</span>
                <select
                  value={newTaskMeetingId}
                  disabled={!newTaskClientId || upcomingMeetings.length === 0}
                  onChange={(event) => setNewTaskMeetingId(event.target.value)}
                >
                  <option value="">No meeting</option>
                  {upcomingMeetings.map((meeting) => (
                    <option key={meeting.id} value={meeting.id}>
                      {meeting.title}
                    </option>
                  ))}
                </select>
              </label>
              {createError && (
                <p className="tasks-error" role="alert">
                  {createError}
                </p>
              )}
              <div className="task-modal-actions">
                <button
                  className="task-cancel-button"
                  type="button"
                  disabled={isCreatingTask}
                  onClick={() => setIsAddTaskOpen(false)}
                >
                  Cancel
                </button>
                <button className="add-task-button" type="submit" disabled={isCreatingTask}>
                  {isCreatingTask ? 'Adding...' : 'Add Task'}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}

      {isLoading && <p role="status">Loading tasks...</p>}
      {error && (
        <p className="tasks-error" role="alert">
          {error}
        </p>
      )}
      {clientsError && (
        <p className="tasks-error" role="alert">
          {clientsError}
        </p>
      )}
      {updateError && (
        <p className="tasks-error" role="alert">
          {updateError}
        </p>
      )}

      {!isLoading && !error && tasks.length === 0 && (
        <p className="tasks-empty">You don&apos;t have any tasks yet.</p>
      )}

      {!isLoading && !error && tasks.length > 0 && (
        <section className="tasks-board">
          {TASK_STATUSES.map(({ value, label }) => {
            const cssSlug = STATUS_CSS_SLUG[value] ?? value
            const columnTasks = filteredTasks.filter((task) => task.task_status === value)

            return (
              <section
                className={`tasks-column tasks-column-${cssSlug}${dropTargetStatus === value ? ' is-drop-target' : ''}`}
                key={value}
                aria-labelledby={`tasks-column-${value}`}
                onDragOver={(event) => {
                  event.preventDefault()
                  event.dataTransfer.dropEffect = 'move'
                  setDropTargetStatus(value)
                }}
                onDragLeave={(event) => {
                  if (!event.currentTarget.contains(event.relatedTarget)) {
                    setDropTargetStatus(null)
                  }
                }}
                onDrop={(event) => {
                  event.preventDefault()
                  const taskId = event.dataTransfer.getData('text/plain') || draggedTaskId || ''
                  const task = tasks.find((item) => item.id === taskId)

                  if (task && task.task_status !== value && !updatingTaskIds.has(task.id)) {
                    void onStatusChange(task, value)
                  }

                  setDraggedTaskId(null)
                  setDropTargetStatus(null)
                }}
              >
                <header className="tasks-column-header">
                  <h2 id={`tasks-column-${value}`}>{label}</h2>
                  <span className="tasks-column-count">{columnTasks.length}</span>
                </header>

                <ul className="tasks-column-list">
                  {columnTasks.map((task) => {
                    const clientName =
                      task.client_display_name ||
                      (task.client_id ? clientNameById.get(task.client_id) : null) ||
                      'No client assigned'
                    const statusSlug = STATUS_CSS_SLUG[task.task_status] ?? task.task_status

                    return (
                      <li
                        className={`tasks-card${draggedTaskId === task.id ? ' is-dragging' : ''}`}
                        key={task.id}
                        draggable={!updatingTaskIds.has(task.id)}
                        onDragStart={(event) => {
                          event.dataTransfer.effectAllowed = 'move'
                          event.dataTransfer.setData('text/plain', task.id)
                          setDraggedTaskId(task.id)
                        }}
                        onDragEnd={() => {
                          setDraggedTaskId(null)
                          setDropTargetStatus(null)
                        }}
                      >
                        <h3>{task.title}</h3>
                        <p className="tasks-card-client">{clientName}</p>
                        <p className="tasks-card-due-date">Due {formatDueDate(task.due_at)}</p>
                        {task.meeting_id && meetingTitleById.get(task.meeting_id) && (
                          <p className="tasks-card-meeting">
                            Meeting: {meetingTitleById.get(task.meeting_id)}
                          </p>
                        )}
                        <label className="tasks-status-field">
                          <span className="tasks-visually-hidden">Move {task.title} to</span>
                          <select
                            className={`tasks-list-status status-${statusSlug}`}
                            value={task.task_status}
                            disabled={updatingTaskIds.has(task.id)}
                            onChange={(event) => void onStatusChange(task, event.target.value)}
                          >
                            {TASK_STATUSES.map((status) => (
                              <option key={status.value} value={status.value}>
                                {status.label}
                              </option>
                            ))}
                          </select>
                        </label>
                      </li>
                    )
                  })}
                  {columnTasks.length === 0 && (
                    <li className="tasks-column-empty">
                      {searchTerm || selectedClientId !== 'all' ? 'No matching tasks' : 'No tasks'}
                    </li>
                  )}
                </ul>
              </section>
            )
          })}
        </section>
      )}
    </main>
  )
}

function TasksPage() {
  const [clients, setClients] = useState([])
  const [meetings, setMeetings] = useState([])
  const [tasks, setTasks] = useState([])
  const [isLoading, setIsLoading] = useState(true)
  const [isClientsLoading, setIsClientsLoading] = useState(true)
  const [error, setError] = useState('')
  const [clientsError, setClientsError] = useState('')
  const [updateError, setUpdateError] = useState('')
  const [createError, setCreateError] = useState('')
  const [isCreatingTask, setIsCreatingTask] = useState(false)
  const [updatingTaskIds, setUpdatingTaskIds] = useState(() => new Set())
  const [reloadTick, setReloadTick] = useState(0)

  useEffect(() => {
    const controller = new AbortController()

    listTasks({ task_type: 'general', limit: 200, signal: controller.signal })
      .then((data) => {
        setTasks(Array.isArray(data) ? data : [])
        setError('')
      })
      .catch((loadError) => {
        if (loadError.name === 'AbortError') return
        setError(loadError.message || 'Unable to load tasks. Please try again.')
      })
      .finally(() => {
        if (!controller.signal.aborted) setIsLoading(false)
      })

    listClients({ limit: 200, signal: controller.signal })
      .then((data) => {
        setClients(Array.isArray(data) ? data : [])
        setClientsError('')
      })
      .catch((loadError) => {
        if (loadError.name === 'AbortError') return
        setClientsError(loadError.message || 'Unable to load clients. Please try again.')
      })
      .finally(() => {
        if (!controller.signal.aborted) setIsClientsLoading(false)
      })

    listMeetings({ limit: 200, signal: controller.signal })
      .then((data) => setMeetings(Array.isArray(data) ? data : []))
      .catch((loadError) => {
        if (loadError.name !== 'AbortError') {
          setClientsError(loadError.message || 'Unable to load meetings. Please try again.')
        }
      })

    return () => controller.abort()
  }, [reloadTick])

  const handleStatusChange = useCallback(async (task, nextStatus) => {
    setUpdatingTaskIds((current) => new Set(current).add(task.id))
    setUpdateError('')

    try {
      const updatedTask = await updateTask(task.id, {
        task_status: nextStatus,
        expected_version: task.version,
      })
      setTasks((current) =>
        current.map((item) => (item.id === task.id ? { ...item, ...updatedTask } : item)),
      )
    } catch (statusError) {
      if (statusError.status === 409) {
        setUpdateError('Task was modified concurrently. Reloading latest state...')
        setReloadTick((n) => n + 1)
      } else {
        setUpdateError(
          statusError instanceof Error
            ? statusError.message
            : 'Unable to update task status. Please try again.',
        )
      }
    } finally {
      setUpdatingTaskIds((current) => {
        const next = new Set(current)
        next.delete(task.id)
        return next
      })
    }
  }, [])

  const handleCreateTask = useCallback(
    async ({ title, dueDate, priority, clientId, meetingId }) => {
      setIsCreatingTask(true)
      setCreateError('')

      try {
        const createdTask = await createTask({
          title,
          task_type: 'general',
          priority: priority || 'medium',
          due_at: dueDate ? dateInputToAwareIso(dueDate) : null,
          client_id: clientId || null,
          meeting_id: meetingId || null,
          task_status: 'todo',
        })
        const matchedClient = clientId ? clients.find((c) => c.id === clientId) : null
        setTasks((current) => [
          ...current,
          {
            ...createdTask,
            client_display_name:
              createdTask.client_display_name ?? matchedClient?.display_name ?? null,
          },
        ])
        return true
      } catch (taskError) {
        setCreateError(
          taskError instanceof Error ? taskError.message : 'Unable to add task. Please try again.',
        )
        return false
      } finally {
        setIsCreatingTask(false)
      }
    },
    [clients],
  )

  return (
    <TasksList
      clients={clients}
      meetings={meetings}
      tasks={tasks}
      isLoading={isLoading}
      isClientsLoading={isClientsLoading}
      error={error}
      clientsError={clientsError}
      updateError={updateError}
      createError={createError}
      isCreatingTask={isCreatingTask}
      updatingTaskIds={updatingTaskIds}
      onStatusChange={handleStatusChange}
      onCreateTask={handleCreateTask}
    />
  )
}

export default TasksPage

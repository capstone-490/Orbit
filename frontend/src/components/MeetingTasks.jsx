import { useState } from 'react'
import { updateTask } from '../api/tasks'
import '../styles/MeetingTasks.css'

export default function MeetingTasks({ tasks = [] }) {
  const [updates, setUpdates] = useState({})
  const [busyIds, setBusyIds] = useState(() => new Set())
  const [error, setError] = useState('')

  const items = tasks.map((task) => ({ ...task, ...updates[task.id] }))

  if (items.length === 0) return null

  const markDone = async (task) => {
    setBusyIds((current) => new Set(current).add(task.id))
    setError('')
    try {
      const updated = await updateTask(task.id, {
        task_status: 'completed',
        expected_version: task.version,
      })
      setUpdates((current) => ({ ...current, [task.id]: updated }))
    } catch (taskError) {
      setError(taskError.message || 'Unable to complete task.')
    } finally {
      setBusyIds((current) => {
        const next = new Set(current)
        next.delete(task.id)
        return next
      })
    }
  }

  return (
    <details className="meeting-tasks">
      <summary>
        {items.length} {items.length === 1 ? 'task' : 'tasks'} for this meeting
      </summary>
      <ul>
        {items.map((task) => (
          <li key={task.id}>
            <span className={task.task_status === 'completed' ? 'is-completed' : ''}>
              {task.title}
            </span>
            {task.task_status !== 'completed' && (
              <button
                type="button"
                disabled={busyIds.has(task.id)}
                onClick={() => void markDone(task)}
              >
                {busyIds.has(task.id) ? 'Updating...' : 'Mark done'}
              </button>
            )}
          </li>
        ))}
      </ul>
      {error && <p role="alert">{error}</p>}
    </details>
  )
}

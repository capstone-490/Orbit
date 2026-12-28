import { useEffect, useMemo, useState } from 'react'
import { updateClient } from '../../api/clients'
import { listMeetings } from '../../api/meetings'
import { listClientNotes } from '../../api/notes'
import { listTasks } from '../../api/tasks'
import { ONBOARDING_STAGE_MAP, ONBOARDING_STAGES, TASK_STATUS_LABEL } from '../../constants/enums'

function formatTimestamp(iso) {
  if (!iso) return ''
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleString([], {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  })
}

export default function ClientTimeline({ client, clientId, onClientUpdated }) {
  const [meetings, setMeetings] = useState([])
  const [tasks, setTasks] = useState([])
  const [notes, setNotes] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [updatingStage, setUpdatingStage] = useState(false)

  useEffect(() => {
    const controller = new AbortController()

    Promise.all([
      listMeetings({ client_id: clientId, limit: 50, signal: controller.signal }),
      listTasks({ client_id: clientId, limit: 50, signal: controller.signal }),
      listClientNotes(clientId, { limit: 50, signal: controller.signal }),
    ])
      .then(([meetingsData, tasksData, notesData]) => {
        setMeetings(meetingsData)
        setTasks(tasksData)
        setNotes(notesData)
        setError('')
      })
      .catch((err) => {
        if (err.name === 'AbortError') return
        setError(err.message || 'Unable to load client timeline.')
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })

    return () => controller.abort()
  }, [clientId])

  const currentStageIndex = ONBOARDING_STAGES.findIndex((s) => s.value === client.onboarding_stage)

  const handleStageChange = async (nextStage) => {
    if (updatingStage) return
    setUpdatingStage(true)
    setError('')
    try {
      const updated = await updateClient(clientId, {
        onboarding_stage: nextStage || null,
      })
      onClientUpdated?.(updated)
    } catch (err) {
      setError(err.message || 'Unable to update planning stage.')
    } finally {
      setUpdatingStage(false)
    }
  }

  const activityItems = useMemo(() => {
    const events = []

    meetings.forEach((m) => {
      events.push({
        id: `meeting-${m.id}`,
        kind: 'Meeting',
        title: m.title,
        meta: `${m.completion_status.replace('_', ' ')} · ${m.duration_minutes} min`,
        timestamp: m.scheduled_at,
      })
    })

    tasks.forEach((t) => {
      events.push({
        id: `task-${t.id}`,
        kind: t.task_type === 'follow_up' ? 'Follow-Up' : 'Task',
        title: t.title,
        meta: TASK_STATUS_LABEL[t.task_status] ?? t.task_status,
        timestamp: t.completed_at || t.due_at || t.created_at,
      })
    })

    notes.forEach((n) => {
      events.push({
        id: `note-${n.id}`,
        kind: 'Note',
        title: n.title,
        meta: n.author_agent_id ? 'AI Agent Note' : 'Advisor Note',
        timestamp: n.updated_at || n.created_at,
      })
    })

    return events
      .filter((e) => e.timestamp)
      .sort((a, b) => new Date(b.timestamp) - new Date(a.timestamp))
  }, [meetings, tasks, notes])

  const stageLabel = client.onboarding_stage
    ? (ONBOARDING_STAGE_MAP[client.onboarding_stage]?.label ?? client.onboarding_stage)
    : 'Not set'

  return (
    <section aria-labelledby="client-timeline-heading">
      <div className="client-section-header">
        <div>
          <h2 id="client-timeline-heading">Planning Stage &amp; Activity</h2>
          <p>Current stage: {stageLabel}</p>
        </div>

        <label>
          Update stage
          <select
            aria-label="Client planning stage"
            value={client.onboarding_stage ?? ''}
            disabled={updatingStage}
            onChange={(e) => void handleStageChange(e.target.value)}
          >
            <option value="">Not set</option>
            {ONBOARDING_STAGES.map(({ value, label }) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
      </div>

      <ol className="onboarding-stage-steps" aria-label="Onboarding progression">
        {ONBOARDING_STAGES.map((stage, index) => {
          const state =
            currentStageIndex === -1
              ? 'upcoming'
              : index < currentStageIndex
                ? 'completed'
                : index === currentStageIndex
                  ? 'current'
                  : 'upcoming'
          return (
            <li key={stage.value} className={`stage-step stage-step-${state}`}>
              <span>{stage.label}</span>
            </li>
          )
        })}
      </ol>

      {error && (
        <p className="clients-error" role="alert">
          {error}
        </p>
      )}

      <h3>Recent Activity</h3>
      {loading ? (
        <p role="status">Loading activity...</p>
      ) : activityItems.length === 0 ? (
        <p className="client-profile-empty">No meetings, tasks, or notes recorded yet.</p>
      ) : (
        <ul className="client-activity-list">
          {activityItems.map((item) => (
            <li key={item.id} className="client-activity-item">
              <div>
                <strong>[{item.kind}]</strong> {item.title}
              </div>
              <small>
                {item.meta} · {formatTimestamp(item.timestamp)}
              </small>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

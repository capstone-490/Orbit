// 50% or more AI-generated code
import { useEffect, useMemo, useRef, useState } from 'react'
import {
  FiActivity,
  FiCalendar,
  FiCheck,
  FiClipboard,
  FiFileText,
  FiPlus,
  FiSearch,
} from 'react-icons/fi'
import { getClientTimeline, updateClient } from '../../api/clients'
import { createClientNote } from '../../api/notes'
import { ONBOARDING_STAGE_MAP, ONBOARDING_STAGES } from '../../constants/enums'
import '../../styles/ClientNotes.css'
import ClientNoteFormDialog from './ClientNoteFormDialog'

const TIMELINE_FILTERS = [
  { value: 'all', label: 'All' },
  { value: 'meetings', label: 'Meetings' },
  { value: 'notes', label: 'Notes & Follow-Ups' },
  { value: 'tasks', label: 'Tasks' },
]

const KIND_LABEL = {
  meeting: 'Meeting',
  note: 'Note',
  follow_up: 'Follow-Up',
  task: 'Task',
}

const KIND_ICON = {
  note: { Icon: FiFileText, tone: 'blue' },
  task: { Icon: FiClipboard, tone: 'amber' },
  follow_up: { Icon: FiClipboard, tone: 'amber' },
  meeting: { Icon: FiCalendar, tone: 'green' },
}

// status value from the API -> badge text + colour
const STATUS_BADGE = {
  todo: { label: 'Pending', tone: 'amber' },
  in_progress: { label: 'In Progress', tone: 'amber' },
  in_review: { label: 'In Review', tone: 'amber' },
  completed: { label: 'Completed', tone: 'green' },
  cancelled: { label: 'Cancelled', tone: 'gray' },
  failed: { label: 'Failed', tone: 'red' },
  scheduled: { label: 'Scheduled', tone: 'blue' },
  rescheduled: { label: 'Rescheduled', tone: 'blue' },
  no_show: { label: 'No-Show', tone: 'red' },
  advisor: { label: 'Advisor Note', tone: 'blue' },
  ai_agent: { label: 'AI Agent Note', tone: 'purple' },
}

const PENDING_STATUSES = new Set(['todo', 'in_progress', 'in_review'])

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

function iconFor(item) {
  if (item.status === 'completed') return { Icon: FiCheck, tone: 'green' }
  return KIND_ICON[item.kind] ?? KIND_ICON.task
}

function badgeFor(item) {
  if (!item.status) return null
  return STATUS_BADGE[item.status] ?? { label: item.status.replaceAll('_', ' '), tone: 'gray' }
}

export default function ClientTimeline({ client, clientId, onClientUpdated }) {
  const [items, setItems] = useState([])
  const [filter, setFilter] = useState('all')
  const [search, setSearch] = useState('')
  const [reloadCount, setReloadCount] = useState(0)
  const [loadedKey, setLoadedKey] = useState(null)
  const requestKey = `${clientId}:${filter}:${reloadCount}`
  const loading = loadedKey !== requestKey
  const [timelineError, setTimelineError] = useState('')
  const [stageError, setStageError] = useState('')
  const [updatingStage, setUpdatingStage] = useState(false)

  // add-note dialog state
  const noteDialogRef = useRef(null)
  const [noteTitle, setNoteTitle] = useState('')
  const [noteContent, setNoteContent] = useState('')
  const [savingNote, setSavingNote] = useState(false)
  const [noteError, setNoteError] = useState('')

  // Refetch whenever the client, the selected chip, or a new note changes things.
  useEffect(() => {
    const controller = new AbortController()
    const key = `${clientId}:${filter}:${reloadCount}`

    getClientTimeline(clientId, { type: filter, signal: controller.signal })
      .then((data) => {
        setItems(data)
        setTimelineError('')
        setLoadedKey(key)
      })
      .catch((err) => {
        if (err.name === 'AbortError') return
        setItems([])
        setTimelineError(err.message || 'Unable to load client timeline.')
        setLoadedKey(key)
      })

    return () => controller.abort()
  }, [clientId, filter, reloadCount])

  const visibleItems = useMemo(() => {
    const q = search.trim().toLowerCase()
    if (!q) return items
    return items.filter((item) => `${item.title} ${item.summary ?? ''}`.toLowerCase().includes(q))
  }, [items, search])

  const currentStageIndex = ONBOARDING_STAGES.findIndex((s) => s.value === client.onboarding_stage)

  const handleStageChange = async (nextStage) => {
    if (updatingStage) return
    setUpdatingStage(true)
    setStageError('')
    try {
      const updated = await updateClient(clientId, {
        onboarding_stage: nextStage || null,
      })
      onClientUpdated?.(updated)
    } catch (err) {
      setStageError(err.message || 'Unable to update planning stage.')
    } finally {
      setUpdatingStage(false)
    }
  }

  const openNoteDialog = () => {
    setNoteTitle('')
    setNoteContent('')
    setNoteError('')
    noteDialogRef.current?.showModal()
  }

  const closeNoteDialog = () => {
    noteDialogRef.current?.close()
  }

  const handleSaveNote = async (event) => {
    event.preventDefault()
    if (!noteContent.trim() || savingNote) return
    setSavingNote(true)
    setNoteError('')
    try {
      await createClientNote(clientId, {
        title: noteTitle.trim() || 'Advisor Note',
        content: noteContent.trim(),
      })
      closeNoteDialog()
      setReloadCount((count) => count + 1) // refetch so the new note shows at the top
    } catch (err) {
      setNoteError(err.message || 'Unable to save note.')
    } finally {
      setSavingNote(false)
    }
  }

  const stageLabel = client.onboarding_stage
    ? (ONBOARDING_STAGE_MAP[client.onboarding_stage]?.label ?? client.onboarding_stage)
    : 'Not set'

  const emptyMessage = search.trim()
    ? `No activity matches "${search.trim()}".`
    : filter === 'all'
      ? 'No meetings, tasks, or notes recorded yet.'
      : 'No activity of this type yet.'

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

      {stageError && (
        <p className="clients-error" role="alert">
          {stageError}
        </p>
      )}

      {/* ---- timeline ---- */}
      <div className="timeline-section">
        <div className="timeline-header">
          <h3>
            <FiActivity className="timeline-header-icon" aria-hidden="true" />
            Timeline
          </h3>
          <button type="button" className="client-notes-add-button" onClick={openNoteDialog}>
            <FiPlus aria-hidden="true" /> Add Note
          </button>
        </div>

        <div className="timeline-controls">
          <fieldset className="timeline-filters">
            <legend>Filter timeline</legend>
            {TIMELINE_FILTERS.map(({ value, label }) => (
              <button
                type="button"
                key={value}
                className="timeline-pill"
                aria-pressed={filter === value}
                onClick={() => setFilter(value)}
              >
                {label}
              </button>
            ))}
          </fieldset>

          <div className="timeline-search">
            <FiSearch aria-hidden="true" />
            <input
              type="search"
              placeholder="Search timeline by keyword…"
              aria-label="Search timeline"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
        </div>

        {loading ? (
          <p role="status">Loading activity...</p>
        ) : timelineError ? (
          <p className="clients-error" role="alert">
            {timelineError}
          </p>
        ) : visibleItems.length === 0 ? (
          <p className="client-profile-empty">{emptyMessage}</p>
        ) : (
          <ol className="timeline-list" aria-label="Client timeline">
            {visibleItems.map((item) => {
              const { Icon, tone } = iconFor(item)
              const badge = badgeFor(item)
              const pending = PENDING_STATUSES.has(item.status)
              return (
                <li key={`${item.kind}-${item.id}`} className="timeline-item">
                  <span
                    className={`timeline-icon timeline-icon--${tone}`}
                    role="img"
                    aria-label={KIND_LABEL[item.kind] ?? item.kind}
                  >
                    <Icon aria-hidden="true" />
                  </span>

                  <article className={`timeline-card${pending ? ' timeline-card--pending' : ''}`}>
                    <div className="timeline-card-header">
                      <div className="timeline-card-title">
                        <strong>{item.title}</strong>
                        {badge && (
                          <span className={`timeline-badge timeline-badge--${badge.tone}`}>
                            {badge.label}
                          </span>
                        )}
                      </div>
                      <time className="timeline-card-date" dateTime={item.occurred_at}>
                        {formatTimestamp(item.occurred_at)}
                      </time>
                    </div>
                    {item.summary && <p className="timeline-card-body">{item.summary}</p>}
                  </article>
                </li>
              )
            })}
          </ol>
        )}
      </div>

      <ClientNoteFormDialog
        dialogRef={noteDialogRef}
        client={client}
        editingNote={null}
        title={noteTitle}
        content={noteContent}
        saving={savingNote}
        formError={noteError}
        onTitleChange={setNoteTitle}
        onContentChange={setNoteContent}
        onClose={closeNoteDialog}
        onSave={handleSaveNote}
      />
    </section>
  )
}

import '../../../styles/DashboardSchedule.css'
import { useEffect, useState } from 'react'
import { FiCalendar } from 'react-icons/fi'
import { getMeetingBriefingNotes, rescheduleMeeting } from '../../api/meetings'

const formatShortTime = (timestamp) => {
  if (!timestamp) return ''
  const date = new Date(timestamp)
  if (Number.isNaN(date.getTime())) return ''
  return date
    .toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit', hour12: true })
    .replace(/\s+/g, '')
    .toUpperCase()
}

const formatShortDate = (timestamp) => {
  if (!timestamp) return ''
  const date = new Date(timestamp)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleDateString([], { month: 'short', day: 'numeric' })
}

const toDateTimeLocalValue = (isoString) => {
  if (!isoString) return ''
  const d = new Date(isoString)
  if (Number.isNaN(d.getTime())) return ''
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

const isMeetingOverdue = (item, now = new Date()) => {
  const status = item.completionStatus?.trim().toLowerCase()
  if (!item.time || status === 'completed' || status === 'cancelled' || status === 'no_show') {
    return false
  }
  const meetingTime = new Date(item.time)
  return !Number.isNaN(meetingTime.getTime()) && meetingTime < now
}

const getMeetingStatusLabel = (item, overdue) => {
  const status = item.completionStatus?.trim().toLowerCase()
  if (status === 'completed') return 'Completed'
  if (status === 'cancelled') return 'Cancelled'
  if (status === 'no_show') return 'No Show'
  if (status === 'rescheduled') return overdue ? 'Overdue' : 'Rescheduled'
  return overdue ? 'Overdue' : 'Scheduled'
}

function BriefingNotesDialog({ meeting, onClose }) {
  const [notes, setNotes] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    getMeetingBriefingNotes(meeting.id, { signal: controller.signal })
      .then(setNotes)
      .catch((err) => {
        if (err.name !== 'AbortError') setError(err.message)
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [meeting.id])

  useEffect(() => {
    const handleKeyDown = (event) => {
      if (event.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [onClose])

  return (
    <div className="modal-backdrop">
      <button
        type="button"
        aria-label="Close meeting details"
        onClick={onClose}
        style={{
          position: 'absolute',
          inset: 0,
          background: 'transparent',
          border: 'none',
          padding: 0,
          cursor: 'default',
        }}
      />
      <section
        className="briefing-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="v2-briefing-title"
        style={{ position: 'relative', zIndex: 1 }}
      >
        <div className="modal-heading">
          <h3 id="v2-briefing-title">{meeting.title || meeting.clientName}</h3>
          <button type="button" onClick={onClose} aria-label="Close">
            ×
          </button>
        </div>
        {meeting.agenda && <p>Agenda: {meeting.agenda}</p>}
        {meeting.meetUrl && (
          <p>
            <a href={meeting.meetUrl} target="_blank" rel="noreferrer">
              Join Meeting Link
            </a>
          </p>
        )}
        <h4>Client Briefing Notes</h4>
        {loading && <p role="status">Loading notes...</p>}
        {error && <p role="alert">{error}</p>}
        {!loading && !error && notes.length === 0 && <p>No briefing notes available.</p>}
        {!loading && !error && notes.length > 0 && (
          <ul>
            {notes.map((note) => (
              <li key={note.id}>
                <strong>{note.title}</strong>
                <p>{note.content}</p>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  )
}

function RescheduleDialog({ meeting, onClose, onSuccess }) {
  const [startLocal, setStartLocal] = useState(() => toDateTimeLocalValue(meeting.time))
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    const handleKeyDown = (event) => {
      if (event.key === 'Escape' && !saving) onClose()
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [onClose, saving])

  const handleSubmit = async (event) => {
    event.preventDefault()
    setError('')
    const startDate = new Date(startLocal)
    if (Number.isNaN(startDate.getTime())) {
      setError('Please select a valid date and time.')
      return
    }
    const durationMin = meeting.durationMinutes || 30
    const endDate = new Date(startDate.getTime() + durationMin * 60_000)

    setSaving(true)
    try {
      await rescheduleMeeting(meeting.id, {
        start_at: startDate.toISOString(),
        end_at: endDate.toISOString(),
      })
      await onSuccess?.()
      onClose()
    } catch (err) {
      setError(err.message || 'Unable to reschedule meeting.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="modal-backdrop">
      <button
        type="button"
        aria-label="Close reschedule dialog"
        disabled={saving}
        onClick={onClose}
        style={{
          position: 'absolute',
          inset: 0,
          background: 'transparent',
          border: 'none',
          padding: 0,
          cursor: 'default',
        }}
      />
      <form
        className="reschedule-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="v2-reschedule-title"
        style={{ position: 'relative', zIndex: 1 }}
        onSubmit={(e) => void handleSubmit(e)}
      >
        <h3 id="v2-reschedule-title">Reschedule {meeting.clientName}</h3>
        <label>
          New start date &amp; time
          <input
            type="datetime-local"
            value={startLocal}
            onChange={(e) => setStartLocal(e.target.value)}
            required
          />
        </label>
        {error && <p role="alert">{error}</p>}
        <div className="modal-actions">
          <button type="button" onClick={onClose} disabled={saving}>
            Cancel
          </button>
          <button type="submit" disabled={saving}>
            {saving ? 'Saving...' : 'Save new time'}
          </button>
        </div>
      </form>
    </div>
  )
}

export default function DashboardSchedule({ scheduleData, onMeetingRescheduled }) {
  const [meetingToReschedule, setMeetingToReschedule] = useState(null)
  const [meetingForBriefing, setMeetingForBriefing] = useState(null)

  return (
    <div className="dashboard-schedule">
      <div className="schedule-header">
        <FiCalendar className="schedule-header-icon" />
        <h2>Today&apos;s Schedule &amp; Consultations</h2>
      </div>

      {scheduleData.length === 0 && (
        <p className="schedule-empty">No upcoming meetings scheduled.</p>
      )}

      {scheduleData.map((item, index) => {
        const overdue = isMeetingOverdue(item)
        const statusLabel = getMeetingStatusLabel(item, overdue)
        const canReschedule =
          (statusLabel === 'Scheduled' || statusLabel === 'Rescheduled') &&
          item.id != null &&
          item.time &&
          new Date(item.time) > new Date()

        return (
          <article
            key={item.id}
            className={`schedule-item${overdue ? ' overdue' : ''}`}
            aria-label={`Meeting with ${item.clientName}`}
          >
            <span className="meeting-time">
              <div className={`item-time ${index === 0 ? 'text-blue' : 'item-time'}`}>
                {formatShortTime(item.time)}
              </div>
              <div className="item-duration">{item.duration}</div>
              <div className="item-date">{formatShortDate(item.time)}</div>
            </span>

            <span className="meeting-details">
              <div className="item-client-name-category">
                <span className="item-client-name">{item.clientName}</span>
                <span className="item-category">{item.category}</span>
              </div>
              {item.agenda && <div className="item-agenda">Agenda: {item.agenda}</div>}
              <div className={`item-status${overdue ? ' overdue-status' : ''}`}>{statusLabel}</div>
              {item.locationOrPlatform && (
                <div className="item-location">{item.locationOrPlatform}</div>
              )}
            </span>

            <div className="schedule-actions">
              <button
                type="button"
                className="briefing-notes-button"
                onClick={() => setMeetingForBriefing(item)}
              >
                View Details
              </button>
              {canReschedule && (
                <button
                  type="button"
                  className="reschedule-button"
                  onClick={() => setMeetingToReschedule(item)}
                >
                  Reschedule
                </button>
              )}
            </div>
          </article>
        )
      })}

      {meetingToReschedule && (
        <RescheduleDialog
          meeting={meetingToReschedule}
          onClose={() => setMeetingToReschedule(null)}
          onSuccess={onMeetingRescheduled}
        />
      )}

      {meetingForBriefing && (
        <BriefingNotesDialog
          meeting={meetingForBriefing}
          onClose={() => setMeetingForBriefing(null)}
        />
      )}
    </div>
  )
}

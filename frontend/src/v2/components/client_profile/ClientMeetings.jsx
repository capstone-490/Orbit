import { useEffect, useState } from 'react'
import { createMeeting, listMeetings, updateMeetingStatus } from '../../api/meetings'

const MEETING_STATUS_OPTIONS = [
  { value: 'scheduled', label: 'Scheduled' },
  { value: 'rescheduled', label: 'Rescheduled' },
  { value: 'completed', label: 'Completed' },
  { value: 'no_show', label: 'No Show' },
  { value: 'cancelled', label: 'Cancelled' },
]

const MEETING_MODE_LABELS = {
  video: 'Video',
  phone: 'Phone',
  in_person: 'In Person',
}

function formatMeetingRange(startIso, durationMinutes) {
  const start = new Date(startIso)
  if (Number.isNaN(start.getTime())) return ''
  return `${start.toLocaleString([], {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  })} (${durationMinutes} min)`
}

export default function ClientMeetings({ client, clientId }) {
  const [meetings, setMeetings] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [busyIds, setBusyIds] = useState(() => new Set())

  // Quick-schedule state
  const [showForm, setShowForm] = useState(false)
  const [title, setTitle] = useState('')
  const [dateStr, setDateStr] = useState('')
  const [timeStr, setTimeStr] = useState('10:00')
  const [durationMinutes, setDurationMinutes] = useState(45)
  const [meetingMode, setMeetingMode] = useState('video')
  const [agenda, setAgenda] = useState('')
  const [saving, setSaving] = useState(false)
  const [formError, setFormError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    listMeetings({ client_id: clientId, limit: 100, signal: controller.signal })
      .then((data) => {
        setMeetings(data)
        setError('')
      })
      .catch((err) => {
        if (err.name === 'AbortError') return
        setError(err.message || 'Unable to load client meetings.')
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [clientId])

  const handleSchedule = async (event) => {
    event.preventDefault()
    setFormError('')

    const start = new Date(`${dateStr}T${timeStr}:00`)
    if (Number.isNaN(start.getTime())) {
      setFormError('Please select a valid date and time.')
      return
    }
    const end = new Date(start.getTime() + Number(durationMinutes) * 60_000)

    setSaving(true)
    try {
      const created = await createMeeting({
        title: title.trim() || `Consultation — ${client.display_name}`,
        start_at: start.toISOString(),
        end_at: end.toISOString(),
        client_id: clientId,
        meeting_mode: meetingMode,
        agenda: agenda.trim() || null,
        is_busy: true,
        create_google_meet: false,
      })
      setMeetings((prev) =>
        [...prev, created].sort((a, b) => new Date(a.scheduled_at) - new Date(b.scheduled_at)),
      )
      setTitle('')
      setDateStr('')
      setAgenda('')
      setShowForm(false)
    } catch (err) {
      if (err.status === 409) {
        setFormError('This slot conflicts with an existing meeting or booking.')
      } else {
        setFormError(err.message || 'Unable to schedule meeting.')
      }
    } finally {
      setSaving(false)
    }
  }

  const handleStatusChange = async (meetingId, nextStatus) => {
    setBusyIds((prev) => new Set(prev).add(meetingId))
    setError('')
    try {
      const updated = await updateMeetingStatus(meetingId, nextStatus)
      setMeetings((prev) => prev.map((m) => (m.id === meetingId ? { ...m, ...updated } : m)))
    } catch (err) {
      setError(err.message || 'Unable to update meeting status.')
    } finally {
      setBusyIds((prev) => {
        const next = new Set(prev)
        next.delete(meetingId)
        return next
      })
    }
  }

  return (
    <section aria-labelledby="client-meetings-heading">
      <div className="client-section-header">
        <h2 id="client-meetings-heading">Client Meetings</h2>
        <button
          type="button"
          className="client-save-button"
          onClick={() => {
            setFormError('')
            setShowForm((open) => !open)
          }}
        >
          {showForm ? 'Cancel' : '+ Schedule Meeting'}
        </button>
      </div>

      {showForm && (
        <form className="client-inline-form" onSubmit={(e) => void handleSchedule(e)}>
          <div className="client-form-grid">
            <label className="client-form-full">
              Title *
              <input
                type="text"
                required
                maxLength={200}
                placeholder={`Consultation — ${client.display_name}`}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
              />
            </label>
            <label>
              Date *
              <input
                type="date"
                required
                value={dateStr}
                onChange={(e) => setDateStr(e.target.value)}
              />
            </label>
            <label>
              Start Time *
              <input
                type="time"
                required
                value={timeStr}
                onChange={(e) => setTimeStr(e.target.value)}
              />
            </label>
            <label>
              Duration
              <select
                value={durationMinutes}
                onChange={(e) => setDurationMinutes(Number(e.target.value))}
              >
                {[15, 30, 45, 60, 90].map((m) => (
                  <option key={m} value={m}>
                    {m} min
                  </option>
                ))}
              </select>
            </label>
            <label>
              Mode
              <select value={meetingMode} onChange={(e) => setMeetingMode(e.target.value)}>
                <option value="video">Video</option>
                <option value="phone">Phone</option>
                <option value="in_person">In Person</option>
              </select>
            </label>
            <label className="client-form-full">
              Agenda
              <textarea
                maxLength={5000}
                value={agenda}
                onChange={(e) => setAgenda(e.target.value)}
              />
            </label>
          </div>
          {formError && (
            <p className="clients-error" role="alert">
              {formError}
            </p>
          )}
          <button type="submit" className="client-save-button" disabled={saving}>
            {saving ? 'Scheduling...' : 'Save Meeting'}
          </button>
        </form>
      )}

      {error && (
        <p className="clients-error" role="alert">
          {error}
        </p>
      )}

      {loading ? (
        <p role="status">Loading meetings...</p>
      ) : meetings.length === 0 ? (
        <p className="client-profile-empty">No meetings scheduled for this client yet.</p>
      ) : (
        <ul className="client-sublist">
          {meetings.map((meeting) => (
            <li key={meeting.id} className="client-sublist-item">
              <div>
                <strong>{meeting.title}</strong>
                <small>
                  {formatMeetingRange(meeting.scheduled_at, meeting.duration_minutes)} ·{' '}
                  {MEETING_MODE_LABELS[meeting.meeting_mode] ?? meeting.meeting_mode}
                  {meeting.location_or_platform ? ` · ${meeting.location_or_platform}` : ''}
                </small>
                {meeting.agenda && <p>{meeting.agenda}</p>}
                {meeting.meeting_url && (
                  <a href={meeting.meeting_url} target="_blank" rel="noreferrer">
                    Join Meeting
                  </a>
                )}
              </div>

              <div className="client-sublist-actions">
                <select
                  aria-label={`Status for ${meeting.title}`}
                  value={meeting.completion_status}
                  disabled={busyIds.has(meeting.id)}
                  onChange={(e) => void handleStatusChange(meeting.id, e.target.value)}
                >
                  {MEETING_STATUS_OPTIONS.map(({ value, label }) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

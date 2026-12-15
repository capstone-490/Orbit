// 50% or more AI-generated code
import { useEffect, useState } from 'react'
import { createMeeting, listMeetings, updateMeetingStatus } from '../../api/meetings'
import { getMeetingTypeLabel, SESSION_TYPES } from '../../constants/sessionTypes'
import OpenPresentationButton from '../OpenPresentationButton'
import { MEETING_MODE_LABEL, MEETING_MODES, MEETING_STATUSES } from '../../constants/enums'

function getMeetingDateParts(startIso) {
  const date = new Date(startIso)
  if (Number.isNaN(date.getTime())) return null

  return {
    day: date.toLocaleDateString([], { day: 'numeric' }),
    month: date.toLocaleDateString([], { month: 'short' }),
    weekday: date.toLocaleDateString([], { weekday: 'short' }),
    date: date.toLocaleDateString([], {
      weekday: 'long',
      month: 'long',
      day: 'numeric',
      year: 'numeric',
    }),
    time: date.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }),
  }
}

export default function ClientMeetings({ client, clientId }) {
  const [meetings, setMeetings] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [busyIds, setBusyIds] = useState(() => new Set())

  const [showForm, setShowForm] = useState(false)
  const [title, setTitle] = useState('')
  const [dateStr, setDateStr] = useState('')
  const [timeStr, setTimeStr] = useState('10:00')
  const [durationMinutes, setDurationMinutes] = useState(45)
  const [meetingMode, setMeetingMode] = useState('video')
  const [category, setCategory] = useState('')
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
        category: category || null,
        agenda: agenda.trim() || null,
        is_busy: true,
        create_google_meet: false,
      })
      setMeetings((prev) =>
        [...prev, created].sort((a, b) => new Date(a.scheduled_at) - new Date(b.scheduled_at)),
      )
      setTitle('')
      setDateStr('')
      setCategory('')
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
    <section className="client-meetings" aria-labelledby="client-meetings-heading">
      <header className="client-meetings-header">
        <div>
          <h2 id="client-meetings-heading">Client Meetings</h2>
          <p>Schedule sessions and keep meeting details in one place.</p>
        </div>
        <button
          type="button"
          className="client-meetings-toggle"
          aria-expanded={showForm}
          aria-controls={showForm ? 'client-meeting-form' : undefined}
          onClick={() => {
            setFormError('')
            setShowForm((open) => !open)
          }}
        >
          {showForm ? 'Close form' : '+ Schedule Meeting'}
        </button>
      </header>

      {showForm && (
        <form
          id="client-meeting-form"
          className="client-meeting-form"
          onSubmit={(e) => void handleSchedule(e)}
        >
          <div className="client-meeting-form-heading">
            <h3>Schedule a meeting</h3>
            <p>Choose a session type, date, and time for this client.</p>
          </div>
          <div className="client-meeting-form-grid">
            <label className="client-meeting-form-full">
              <span>
                Meeting title <small>Optional</small>
              </span>
              <input
                type="text"
                maxLength={200}
                placeholder={`Consultation — ${client.display_name}`}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
              />
            </label>
            <label>
              <span>
                Date <small>Required</small>
              </span>
              <input
                type="date"
                required
                value={dateStr}
                onChange={(e) => setDateStr(e.target.value)}
              />
            </label>
            <label>
              <span>
                Start time <small>Required</small>
              </span>
              <input
                type="time"
                required
                value={timeStr}
                onChange={(e) => setTimeStr(e.target.value)}
              />
            </label>
            <label>
              Session type
              <select value={category} onChange={(e) => setCategory(e.target.value)}>
                <option value="">General meeting</option>
                {Object.entries(SESSION_TYPES).map(([value, sessionType]) => (
                  <option key={value} value={value}>
                    {sessionType.label}
                  </option>
                ))}
              </select>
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
              Meeting mode
              <select value={meetingMode} onChange={(e) => setMeetingMode(e.target.value)}>
                {MEETING_MODES.map(({ value, label }) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            <label className="client-meeting-form-full">
              <span>
                Agenda <small>Optional</small>
              </span>
              <textarea
                maxLength={5000}
                placeholder="Add topics or notes for this meeting."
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
          <div className="client-meeting-form-actions">
            <button
              type="button"
              className="client-meeting-cancel"
              disabled={saving}
              onClick={() => {
                setFormError('')
                setShowForm(false)
              }}
            >
              Cancel
            </button>
            <button type="submit" className="client-meeting-submit" disabled={saving}>
              {saving ? 'Scheduling...' : 'Save Meeting'}
            </button>
          </div>
        </form>
      )}

      {error && (
        <p className="clients-error" role="alert">
          {error}
        </p>
      )}

      {loading ? (
        <p className="client-meetings-state" role="status">
          Loading meetings...
        </p>
      ) : meetings.length === 0 ? (
        <div className="client-meetings-empty">
          <h3>No meetings yet</h3>
          <p>Schedule a meeting to keep this client&apos;s conversations organized.</p>
        </div>
      ) : (
        <ul className="client-meetings-list">
          {meetings.map((meeting) => {
            const dateParts = getMeetingDateParts(meeting.scheduled_at)
            const statusLabel =
              MEETING_STATUSES.find(({ value }) => value === meeting.completion_status)?.label ??
              meeting.completion_status

            return (
              <li key={meeting.id} className="client-meeting-card">
                <div className="client-meeting-date" aria-hidden="true">
                  {dateParts ? (
                    <>
                      <span>{dateParts.weekday}</span>
                      <strong>{dateParts.day}</strong>
                      <span>{dateParts.month}</span>
                    </>
                  ) : (
                    <span className="client-meeting-date-missing">
                      Date
                      <br />
                      not set
                    </span>
                  )}
                </div>
                <div className="client-meeting-content">
                  <div className="client-meeting-title-row">
                    <h3>{meeting.title}</h3>
                    <span className="client-meeting-type">
                      {getMeetingTypeLabel(meeting.category)}
                    </span>
                    <span className={`client-meeting-status status-${meeting.completion_status}`}>
                      {statusLabel}
                    </span>
                  </div>
                  <div className="client-meeting-meta">
                    {dateParts ? (
                      <time dateTime={meeting.scheduled_at}>
                        {dateParts.date} · {dateParts.time}
                      </time>
                    ) : (
                      <span>Date and time unavailable</span>
                    )}
                    <span>{meeting.duration_minutes} min</span>
                    <span>
                      {MEETING_MODE_LABEL[meeting.meeting_mode] ?? meeting.meeting_mode}
                    </span>
                    {meeting.location_or_platform && (
                      <span>{meeting.location_or_platform}</span>
                    )}
                  </div>
                  {meeting.agenda && <p className="client-meeting-agenda">{meeting.agenda}</p>}
                  <div className="client-meeting-links">
                    {meeting.meeting_url && (
                      <a href={meeting.meeting_url} target="_blank" rel="noreferrer">
                        Join Meeting
                      </a>
                    )}
                    <OpenPresentationButton
                      clientId={clientId}
                      meetingType={meeting.category}
                    />
                  </div>
                </div>
                <label className="client-meeting-status-control">
                  <span>Status</span>
                  <select
                    aria-label={`Status for ${meeting.title}`}
                    value={meeting.completion_status}
                    disabled={busyIds.has(meeting.id)}
                    onChange={(e) => void handleStatusChange(meeting.id, e.target.value)}
                  >
                    {MEETING_STATUSES.map(({ value, label }) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}

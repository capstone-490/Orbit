// 50% or more AI-generated code
import { useEffect, useState } from 'react'
import { getCurrentAdvisor } from '../../services/AuthApi'
import { getClientMeetings, splitClientMeetings } from '../../services/MeetingApi'

const dateFormat = new Intl.DateTimeFormat(undefined, {
  weekday: 'short',
  month: 'short',
  day: 'numeric',
  year: 'numeric',
})
const timeFormat = new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' })

const STATUS_LABELS = {
  Completed: 'Completed',
  Cancelled: 'Cancelled',
  Scheduled: 'Not marked complete',
}

// "Wed, Dec 9, 2026 · 10:00 AM – 10:45 AM"
function formatMeetingTime(meeting) {
  const start = new Date(meeting.meeting_date)
  const day = dateFormat.format(start)
  if (!meeting.duration_minutes) return `${day} · ${timeFormat.format(start)}`
  const end = new Date(start.getTime() + meeting.duration_minutes * 60000)
  return `${day} · ${timeFormat.format(start)} – ${timeFormat.format(end)}`
}

function ClientMeetings({ clientId }) {
  const [meetings, setMeetings] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true

    getCurrentAdvisor()
      .then((advisor) => getClientMeetings(advisor.id, Number(clientId)))
      .then((rows) => active && setMeetings(rows))
      .catch((loadError) => active && setError(loadError.message))

    return () => {
      active = false
    }
  }, [clientId])

  if (error) {
    return (
      <p className="clients-error" role="alert">
        {error}
      </p>
    )
  }
  if (meetings === null) return <p role="status">Loading meetings...</p>

  const { next, previous } = splitClientMeetings(meetings)

  return (
    <div className="client-meetings">
      <section aria-labelledby="client-next-meeting-heading">
        <h2 id="client-next-meeting-heading">Next meeting</h2>
        {next ? (
          <div className="client-meetings-next">
            <p className="client-meetings-time">{formatMeetingTime(next)}</p>
            {next.meeting_uri && (
              <a href={next.meeting_uri} target="_blank" rel="noopener noreferrer">
                Join Google Meet
              </a>
            )}
          </div>
        ) : (
          <p className="client-meetings-empty">No upcoming meeting scheduled.</p>
        )}
      </section>

      <section aria-labelledby="client-previous-meetings-heading">
        <h2 id="client-previous-meetings-heading">Previous meetings</h2>
        {previous.length === 0 ? (
          <p className="client-meetings-empty">No previous meetings.</p>
        ) : (
          <ul className="client-meetings-list">
            {previous.map((meeting) => (
              <li key={meeting.id}>
                <span>{formatMeetingTime(meeting)}</span>
                <span
                  className={`client-meetings-badge client-meetings-badge-${meeting.completion_status.toLowerCase()}`}
                >
                  {STATUS_LABELS[meeting.completion_status] ?? meeting.completion_status}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  )
}

export default ClientMeetings

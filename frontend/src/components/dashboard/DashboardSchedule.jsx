// 50% or more AI-generated code
import { useState } from 'react'
import { FiCalendar } from 'react-icons/fi'
import OpenPresentationButton from '../OpenPresentationButton'
import '../../styles/DashboardSchedule.css'
import MeetingTasks from '../MeetingTasks'
import BriefingNotesModal from './BriefingNotesModal'
import RescheduleMeetingModal from './RescheduleMeetingModal'

const formatShortTime = (timestamp) => {
  if (!timestamp) return ''
  const date = new Date(timestamp)
  if (Number.isNaN(date.getTime())) return ''

  return date
    .toLocaleTimeString('en-US', {
      hour: 'numeric',
      minute: '2-digit',
      hour12: true,
    })
    .replace(/\s+/g, '')
    .toUpperCase()
}

const formatShortDate = (timestamp) => {
  if (!timestamp) return ''
  const date = new Date(timestamp)
  if (Number.isNaN(date.getTime())) return ''

  return date.toLocaleDateString([], {
    month: 'short',
    day: 'numeric',
  })
}

const getCompletionStatus = (item) => item.completionStatus?.trim().toLowerCase()

const isMeetingOverdue = (item, now = new Date()) => {
  const status = getCompletionStatus(item)
  if (!item.time || status === 'completed' || status === 'cancelled' || status === 'no_show') {
    return false
  }
  const meetingTime = new Date(item.time)
  return !Number.isNaN(meetingTime.getTime()) && meetingTime < now
}

const getMeetingStatusLabel = (item, overdue) => {
  const status = getCompletionStatus(item)
  if (status === 'completed') return 'Completed'
  if (status === 'cancelled') return 'Cancelled'
  if (status === 'no_show') return 'No Show'
  if (status === 'rescheduled') return overdue ? 'Overdue' : 'Rescheduled'
  return overdue ? 'Overdue' : 'Scheduled'
}

function DashboardSchedule({ scheduleData, onMeetingRescheduled }) {
  const [meetingToReschedule, setMeetingToReschedule] = useState(null)
  const [meetingForBriefing, setMeetingForBriefing] = useState(null)

  return (
    <div className="dashboard-schedule">
      <div className="schedule-header">
        <FiCalendar className="schedule-header-icon" />
        <h2>Today&apos;s Schedule &amp; Consultations</h2>
      </div>

      {scheduleData.length === 0 && (
        <p className="schedule-empty">
          No meetings this week. <a href="/calendar">Go to Calendar</a>
        </p>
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
            key={item.id || `${item.time}-${item.clientName}`}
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
              <MeetingTasks tasks={item.linkedTasks} />
            </span>

            <div className="schedule-actions">
              <OpenPresentationButton clientId={item.clientId} meetingType={item.category} />
              {item.id != null && (
                <button
                  type="button"
                  className="briefing-notes-button"
                  onClick={() => setMeetingForBriefing(item)}
                >
                  View Details
                </button>
              )}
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
        <RescheduleMeetingModal
          meeting={meetingToReschedule}
          onClose={() => setMeetingToReschedule(null)}
          onSuccess={onMeetingRescheduled}
        />
      )}
      {meetingForBriefing && (
        <BriefingNotesModal
          meeting={meetingForBriefing}
          onClose={() => setMeetingForBriefing(null)}
        />
      )}
    </div>
  )
}

export default DashboardSchedule

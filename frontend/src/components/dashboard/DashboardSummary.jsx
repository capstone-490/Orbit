import { FiCalendar, FiClipboard, FiClock, FiUsers } from 'react-icons/fi'
import { awareIsoToDateInput, isTerminalTaskStatus } from '../../constants/enums'
import '../../styles/DashboardSummary.css'

const isTaskOverdue = (task, now) => {
  const dateKey = awareIsoToDateInput(task.due_at)
  if (!dateKey) return false

  const dueDate = new Date(`${dateKey}T00:00:00`)
  if (Number.isNaN(dueDate.getTime())) return false

  return dueDate < new Date(now.getFullYear(), now.getMonth(), now.getDate())
}

const parseMeetingTime = (meeting) => {
  const raw = meeting.time ?? meeting.scheduled_at
  if (!raw) return null
  const meetingTime = new Date(raw)
  return Number.isNaN(meetingTime.getTime()) ? null : meetingTime
}

const isUpcomingMeeting = (meeting, now) => {
  const status = (meeting.completionStatus ?? meeting.completion_status)?.trim().toLowerCase()
  if (status === 'completed' || status === 'cancelled' || status === 'no_show') {
    return false
  }
  const meetingTime = parseMeetingTime(meeting)
  return meetingTime !== null && meetingTime >= now
}

const formatMeetingTime = (timestamp) => {
  if (!timestamp) return 'No upcoming meetings'
  const date = new Date(timestamp)
  if (Number.isNaN(date.getTime())) return 'No upcoming meetings'
  return date.toLocaleString('en-US')
}

function DashboardSummary({ tasks = [], schedule = [], clients = [] }) {
  const now = new Date()

  const clientCount = clients.length

  const clientNewCount = clients.filter((client) => {
    if (!client.created_at) return false
    const clientDate = new Date(client.created_at)
    return (
      !Number.isNaN(clientDate.getTime()) &&
      clientDate.getFullYear() === now.getFullYear() &&
      clientDate.getMonth() === now.getMonth()
    )
  }).length

  const upcomingMeetings = schedule
    .filter((meeting) => isUpcomingMeeting(meeting, now))
    .sort((first, second) => parseMeetingTime(first) - parseMeetingTime(second))

  const meetingCount = upcomingMeetings.length
  const nextMeeting =
    upcomingMeetings.length > 0
      ? formatMeetingTime(upcomingMeetings[0].time ?? upcomingMeetings[0].scheduled_at)
      : 'No upcoming meetings'

  const openTasks = tasks.filter((task) => !isTerminalTaskStatus(task.task_status))
  const pendingTaskCount = openTasks.length
  const overdueTaskCount = openTasks.filter((task) => isTaskOverdue(task, now)).length

  return (
    <section className="dashboard-summary">
      <article className="summary-card" aria-label="Total clients">
        <div className="summary-card-content">
          <span className="card-title">TOTAL CLIENTS</span>

          <div className="card-body">
            <span className="primary-value">{clientCount}</span>
            <span className="secondary-value clients-status">+{clientNewCount} this month</span>
          </div>
        </div>

        <div className="card-icon clients-icon">
          <FiUsers />
        </div>
      </article>

      <article className="summary-card" aria-label="Upcoming meetings">
        <div className="summary-card-content">
          <span className="card-title">UPCOMING MEETINGS</span>

          <div className="card-body">
            <span className="primary-value">{meetingCount}</span>
            <span className="secondary-value meetings-status">
              <FiClock />
              Next: {nextMeeting}
            </span>
          </div>
        </div>

        <div className="card-icon meetings-icon">
          <FiCalendar />
        </div>
      </article>

      <article className="summary-card" aria-label="Pending tasks">
        <div className="summary-card-content">
          <span className="card-title">PENDING TASKS</span>

          <div className="card-body">
            <span className="primary-value">{pendingTaskCount}</span>
            <span className="secondary-value tasks-status">
              {overdueTaskCount > 0 && <FiClock />}
              {overdueTaskCount} overdue
            </span>
          </div>
        </div>

        <div className="card-icon tasks-icon">
          <FiClipboard />
        </div>
      </article>
    </section>
  )
}

export default DashboardSummary

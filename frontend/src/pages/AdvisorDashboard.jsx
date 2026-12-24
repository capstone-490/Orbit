// 50% or more AI-generated code
import { useCallback, useEffect, useState } from 'react'
import { getMyAdvisorProfile } from '../api/advisors'
import { listClients } from '../api/clients'
import { listMeetings } from '../api/meetings'
import { listTasks } from '../api/tasks'
import DashboardAiCopilot from '../components/dashboard/DashboardAiCopilot'
import DashboardHeader from '../components/dashboard/DashboardHeader'
import DashboardPriorityActions from '../components/dashboard/DashboardPriorityActions'
import DashboardSchedule from '../components/dashboard/DashboardSchedule'
import DashboardSummary from '../components/dashboard/DashboardSummary'
import DashboardTasks from '../components/dashboard/DashboardTasks'
import { usePriorityActions } from '../hooks/usePriorityActions'
import '../styles/AdvisorDashboard.css'

function mapMeetingsToSchedule(meetings) {
  return meetings.map((meeting) => ({
    id: meeting.id,
    title: meeting.title,
    time: meeting.scheduled_at,
    duration: `${meeting.duration_minutes} min`,
    durationMinutes: meeting.duration_minutes,
    clientId: meeting.client_id,
    clientName: meeting.client_display_name || meeting.title,
    category: meeting.category || 'Consultation',
    agenda: meeting.agenda || '',
    completionStatus: meeting.completion_status,
    locationOrPlatform: meeting.location_or_platform,
    meetUrl: meeting.meeting_url,
    linkedTasks: meeting.linked_tasks ?? [],
  }))
}

// helper functions for advisor's timezone
function getLocalDateParts(date, timeZone) {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(date)

  return Object.fromEntries(parts.map(({ type, value }) => [type, value]))
}

function getUtcIsoForLocalMidnight(dateParts, timeZone) {
  const targetUtc = Date.UTC(
    Number(dateParts.year),
    Number(dateParts.month) - 1,
    Number(dateParts.day),
  )

  let timestamp = targetUtc

  for (let i = 0; i < 4; i += 1) {
    const parts = new Intl.DateTimeFormat('en-CA', {
      timeZone,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hourCycle: 'h23',
    }).formatToParts(new Date(timestamp))

    const values = Object.fromEntries(parts.map(({ type, value }) => [type, value]))

    const representedUtc = Date.UTC(
      Number(values.year),
      Number(values.month) - 1,
      Number(values.day),
      Number(values.hour),
      Number(values.minute),
      Number(values.second),
    )

    timestamp += targetUtc - representedUtc
  }

  return new Date(timestamp).toISOString()
}

function getDashboardMeetingRange(timeZone) {
  const today = getLocalDateParts(new Date(), timeZone)

  const endDate = new Date(
    Date.UTC(Number(today.year), Number(today.month) - 1, Number(today.day) + 7),
  )

  const endDateParts = {
    year: String(endDate.getUTCFullYear()),
    month: String(endDate.getUTCMonth() + 1).padStart(2, '0'),
    day: String(endDate.getUTCDate()).padStart(2, '0'),
  }

  return {
    start_after: getUtcIsoForLocalMidnight(today, timeZone),
    end_before: getUtcIsoForLocalMidnight(endDateParts, timeZone),
  }
}

function AdvisorDashboard() {
  const [tasks, setTasks] = useState([])
  const [schedule, setSchedule] = useState([])
  const [clients, setClients] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [advisorTimezone, setAdvisorTimezone] = useState('America/Toronto')

  const priorityActions = usePriorityActions()

  useEffect(() => {
    const controller = new AbortController()

    Promise.all([
      listTasks({ task_type: 'general', limit: 200, signal: controller.signal }),
      listClients({ limit: 200, signal: controller.signal }),
      getMyAdvisorProfile({ signal: controller.signal }),
    ])
      .then(async ([tasksData, clientsData, profile]) => {
        const timezone = profile.timezone || 'America/Toronto'

        const meetingsData = await listMeetings({
          ...getDashboardMeetingRange(timezone),
          limit: 200,
          signal: controller.signal,
        })

        if (controller.signal.aborted) return

        setTasks(tasksData)
        setSchedule(mapMeetingsToSchedule(meetingsData))
        setClients(clientsData)
        setAdvisorTimezone(timezone)
        setError(null)
      })
      .catch((err) => {
        if (err.name === 'AbortError' || controller.signal.aborted) return
        setError(err.message || 'Failed to fetch dashboard data')
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })

    return () => controller.abort()
  }, [])

  const handleTaskUpdated = useCallback((updatedTask) => {
    setTasks((current) =>
      current.map((task) => (task.id === updatedTask.id ? { ...task, ...updatedTask } : task)),
    )
  }, [])

  const handleReloadTasks = useCallback(async () => {
    const latest = await listTasks({ task_type: 'general', limit: 200 })
    setTasks(latest)
  }, [])

  const handleMeetingRescheduled = useCallback(async () => {
    const meetingsData = await listMeetings({
      ...getDashboardMeetingRange(advisorTimezone),
      limit: 200,
    })

    setSchedule(mapMeetingsToSchedule(meetingsData))
  }, [advisorTimezone])

  if (loading) {
    return <p role="status">Please wait</p>
  }

  if (error) {
    return <p role="alert">Could not load dashboard data: {error}</p>
  }

  return (
    <main className="advisor-dashboard">
      <DashboardHeader />
      <DashboardSummary tasks={tasks} schedule={schedule} clients={clients} />

      <div className="dashboard-overview">
        <div className="dashboard-card">
          <DashboardSchedule
            scheduleData={schedule}
            onMeetingRescheduled={handleMeetingRescheduled}
          />
        </div>

        <div className="dashboard-side-column">
          <div className="dashboard-card">
            <DashboardTasks
              priorityTasks={tasks}
              onTaskUpdated={handleTaskUpdated}
              onTasksReload={handleReloadTasks}
            />
          </div>

          <div className="dashboard-card">
            <DashboardPriorityActions
              actions={priorityActions.actions}
              total={priorityActions.total}
              loading={priorityActions.loading}
              error={priorityActions.error}
              onRetry={priorityActions.retry}
              onComplete={priorityActions.completeAction}
            />
          </div>

          <div className="dashboard-card">
            <DashboardAiCopilot
              actions={priorityActions.actions}
              actionsLoading={priorityActions.loading}
              aiStatus={priorityActions.aiStatus}
              aiEnabled={priorityActions.aiEnabled}
              suggestions={priorityActions.suggestions}
              onToggleAi={priorityActions.setAiEnabled}
              onApprove={priorityActions.approveSuggestion}
              onDismiss={priorityActions.dismissSuggestion}
              onRefresh={priorityActions.refreshSuggestions}
            />
          </div>
        </div>
      </div>
    </main>
  )
}

export default AdvisorDashboard

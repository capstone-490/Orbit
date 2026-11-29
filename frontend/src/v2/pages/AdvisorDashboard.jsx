import { useCallback, useEffect, useMemo, useState } from 'react'
import '../../styles/AdvisorDashboard.css'
import DashboardAiCopilot from '../../components/dashboard/DashboardAiCopilot'
import DashboardHeader from '../../components/dashboard/DashboardHeader'
import DashboardPriorityActions from '../../components/dashboard/DashboardPriorityActions'
import DashboardSummary from '../../components/dashboard/DashboardSummary'
import { getAdvisorDashboard } from '../../services/AdvisorDashboardApi'
import { listClients } from '../api/clients'
import { listMeetings } from '../api/meetings'
import { listTasks } from '../api/tasks'
import DashboardSchedule from '../components/dashboard/DashboardSchedule'
import DashboardTasks from '../components/dashboard/DashboardTasks'
import { awareIsoToDateInput } from '../constants/enums'
import { usePriorityActions } from '../hooks/usePriorityActions'

const V2_TO_SUMMARY_STATUS = {
  todo: 'TO_DO',
  in_progress: 'IN_PROGRESS',
  in_review: 'IN_REVIEW',
  completed: 'COMPLETED',
  cancelled: 'CANCELLED',
  failed: 'FAILED',
}

function mapMeetingsToSchedule(meetings) {
  return meetings.map((meeting) => ({
    id: meeting.id,
    title: meeting.title,
    time: meeting.scheduled_at,
    duration: `${meeting.duration_minutes} min`,
    durationMinutes: meeting.duration_minutes,
    clientName: meeting.client_display_name || meeting.title,
    category: meeting.category || 'Consultation',
    agenda: meeting.agenda || '',
    completionStatus: meeting.completion_status,
    locationOrPlatform: meeting.location_or_platform,
    meetUrl: meeting.meeting_url,
  }))
}

export default function AdvisorDashboard() {
  const [dashboardData, setDashboardData] = useState(null)
  const [tasks, setTasks] = useState([])
  const [schedule, setSchedule] = useState([])
  const [clients, setClients] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const priorityActions = usePriorityActions()

  useEffect(() => {
    const controller = new AbortController()

    Promise.all([
      listTasks({ task_type: 'general', limit: 200, signal: controller.signal }),
      listMeetings({ limit: 200, signal: controller.signal }),
      listClients({ limit: 200, signal: controller.signal }),
      getAdvisorDashboard().catch(() => ({ dashboardSummaryData: [] })),
    ])
      .then(([tasksData, meetingsData, clientsData, summaryTemplate]) => {
        setTasks(tasksData)
        setSchedule(mapMeetingsToSchedule(meetingsData))
        setClients(clientsData)
        setDashboardData(summaryTemplate)
        setError(null)
      })
      .catch((err) => {
        if (err.name === 'AbortError') return
        setError(err.message || 'Failed to fetch dashboard data')
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })

    return () => controller.abort()
  }, [])

  // Keep DashboardSummary's task-completion counters compatible with v1 shape
  const summaryTasks = useMemo(
    () =>
      tasks.map((task) => ({
        ...task,
        taskTitle: task.title,
        clientName: task.client_display_name,
        dueDate: awareIsoToDateInput(task.due_at),
        status: V2_TO_SUMMARY_STATUS[task.task_status] ?? task.task_status,
      })),
    [tasks],
  )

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
    const meetingsData = await listMeetings({ limit: 200 })
    setSchedule(mapMeetingsToSchedule(meetingsData))
  }, [])

  if (loading) {
    return <p role="status">Please wait</p>
  }
  if (error) {
    return <p role="alert">Could not load dashboard data: {error}</p>
  }
  if (!dashboardData) {
    return <p role="alert">Could not load dashboard data.</p>
  }

  return (
    <main className="advisor-dashboard">
      <DashboardHeader />
      <DashboardSummary
        dashboardSummaryData={dashboardData.dashboardSummaryData ?? []}
        tasks={summaryTasks}
        schedule={schedule}
        clients={clients}
      />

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

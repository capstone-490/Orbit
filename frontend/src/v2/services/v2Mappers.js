const V2_TO_UI_TASK_STATUS = {
  todo: 'TO_DO',
  in_progress: 'IN_PROGRESS',
  in_review: 'IN_REVIEW',
  completed: 'COMPLETED',
  cancelled: 'CANCELLED',
  failed: 'FAILED',
}

const UI_TO_V2_TASK_STATUS = {
  TO_DO: 'todo',
  IN_PROGRESS: 'in_progress',
  IN_REVIEW: 'in_review',
  COMPLETED: 'completed',
  CANCELLED: 'cancelled',
  FAILED: 'failed',
}

const V2_TO_FOLLOW_UP_STATUS = {
  todo: 'Pending',
  in_progress: 'In Progress',
  in_review: 'In Progress',
  completed: 'Completed',
  cancelled: 'Cancelled',
  failed: 'Cancelled',
}

const FOLLOW_UP_TO_V2_STATUS = {
  Pending: 'todo',
  'In Progress': 'in_progress',
  Completed: 'completed',
  Cancelled: 'cancelled',
}

const V2_TO_STAGE_LABEL = {
  corporate_introduction: 'Corporate Introduction',
  investment_education: 'Investment Education',
  tax_education: 'Tax Education',
  insurance_education: 'Insurance Education',
  financial_needs_analysis: 'Financial Needs Analysis',
  financial_plan: 'Financial Plan',
}

const STAGE_LABEL_TO_V2 = Object.fromEntries(
  Object.entries(V2_TO_STAGE_LABEL).map(([k, v]) => [v, k]),
)

const V2_TO_PRIORITY_LABEL = {
  low: 'Low',
  medium: 'Medium',
  high: 'High',
}

export function toV2TaskStatus(uiStatus) {
  if (!uiStatus) return 'todo'
  return (
    UI_TO_V2_TASK_STATUS[uiStatus] ??
    FOLLOW_UP_TO_V2_STATUS[uiStatus] ??
    String(uiStatus).toLowerCase()
  )
}

export function toV2Priority(priority) {
  if (!priority) return 'medium'
  return String(priority).trim().toLowerCase()
}

export function fromV2Priority(priority) {
  return V2_TO_PRIORITY_LABEL[priority] ?? priority
}

export function toV2OnboardingStage(stage) {
  if (!stage) return null
  return STAGE_LABEL_TO_V2[stage] ?? String(stage).trim().toLowerCase()
}

export function fromV2OnboardingStage(stage) {
  if (!stage) return null
  return V2_TO_STAGE_LABEL[stage] ?? stage
}

export function dateInputToIsoDueAt(dateString) {
  if (!dateString) return null
  if (dateString.includes('T')) return new Date(dateString).toISOString()
  return new Date(`${dateString}T23:59:59`).toISOString()
}

export function mapV2Task(task, clientsById = null) {
  const clientId = task.client_id ?? null
  const fallbackClientName =
    clientId && clientsById ? (clientsById.get(clientId)?.name ?? null) : null
  const dueDate = task.due_at ? task.due_at.slice(0, 10) : null

  return {
    id: task.id,
    advisorId: task.advisor_membership_id,
    taskTitle: task.title,
    description: task.description,
    dueDate,
    dueAt: task.due_at,
    status: V2_TO_UI_TASK_STATUS[task.task_status] ?? task.task_status.toUpperCase(),
    priority: task.priority,
    taskType: task.task_type,
    version: task.version,
    createdAt: task.created_at,
    clientId,
    clientName: task.client_display_name ?? fallbackClientName,
  }
}

export function mapV2TaskToFollowUp(task) {
  return {
    id: task.id,
    advisor_id: task.advisor_membership_id,
    client_id: task.client_id,
    reason: task.title,
    financial_planning_stage: fromV2OnboardingStage(task.onboarding_stage),
    due_date: task.due_at ? task.due_at.slice(0, 10) : null,
    priority: fromV2Priority(task.priority),
    status: V2_TO_FOLLOW_UP_STATUS[task.task_status] ?? task.task_status,
    discussion_notes: task.description,
    version: task.version,
    created_at: task.created_at,
    updated_at: task.updated_at,
  }
}

export function mapV2PriorityAction(item) {
  return {
    ...item,
    follow_up_id: item.task_id,
    reason: item.title,
    financial_planning_stage: fromV2OnboardingStage(item.onboarding_stage),
    priority: fromV2Priority(item.priority),
    status: V2_TO_FOLLOW_UP_STATUS[item.task_status] ?? item.task_status,
  }
}

export function mapV2Client(client) {
  return {
    id: client.id,
    name: client.display_name,
    displayName: client.display_name,
    email: client.email,
    phoneNumber: client.phone,
    address: client.address,
    age: client.age,
    dateOfBirth: client.date_of_birth,
    occupation: client.occupation,
    timeline: fromV2OnboardingStage(client.onboarding_stage),
    advisorId: client.primary_advisor_membership_id,
    status: client.status,
    createdAt: client.created_at,
    updatedAt: client.updated_at,
  }
}

export function mapV2MeetingToSchedule(meeting) {
  return {
    id: meeting.id,
    title: meeting.title,
    time: meeting.scheduled_at,
    duration: `${meeting.duration_minutes} min`,
    durationMinutes: meeting.duration_minutes,
    clientId: meeting.client_id,
    clientName: meeting.client_display_name ?? 'Client',
    category: meeting.category || 'Consultation',
    agenda: meeting.agenda || '',
    completionStatus: meeting.completion_status,
    locationOrPlatform: meeting.location_or_platform,
    meetingUrl: meeting.meeting_url,
  }
}

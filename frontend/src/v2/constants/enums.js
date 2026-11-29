// 50% or more AI-generated code
export const UUID_REGEX = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

export function isUuid(value) {
  return typeof value === 'string' && UUID_REGEX.test(value)
}

export function getBrowserTimezone() {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || 'America/Toronto'
  } catch {
    return 'America/Toronto'
  }
}

/**
 * Converts a YYYY-MM-DD <input type="date"> string to an RFC3339 timezone-aware
 * ISO timestamp anchored at 12:00 local time so UTC conversion never shifts the
 * calendar date backward or forward in the advisor's timezone.
 */
export function dateInputToAwareIso(dateStr) {
  if (!dateStr) return null
  const [year, month, day] = dateStr.split('-').map(Number)
  if (!year || !month || !day) return null
  return new Date(year, month - 1, day, 12, 0, 0).toISOString()
}

export function awareIsoToDateInput(isoStr) {
  if (!isoStr) return ''
  const date = new Date(isoStr)
  if (Number.isNaN(date.getTime())) return ''
  const y = date.getFullYear()
  const m = String(date.getMonth() + 1).padStart(2, '0')
  const d = String(date.getDate()).padStart(2, '0')
  return `${y}-${m}-${d}`
}

export const ONBOARDING_STAGES = [
  { value: 'corporate_introduction', label: 'Corporate Introduction', shortLabel: 'Corporate' },
  {
    value: 'investment_education',
    label: 'Investment Education',
    shortLabel: 'Investment Education',
  },
  { value: 'tax_education', label: 'Tax Education', shortLabel: 'Tax Education' },
  { value: 'insurance_education', label: 'Insurance Education', shortLabel: 'Insurance Education' },
  { value: 'financial_needs_analysis', label: 'Financial Needs Analysis', shortLabel: 'FNA' },
  { value: 'financial_plan', label: 'Financial Plan', shortLabel: 'Financial Plan' },
]

export const ONBOARDING_STAGE_MAP = Object.fromEntries(ONBOARDING_STAGES.map((s) => [s.value, s]))

export const TASK_STATUSES = [
  { value: 'todo', label: 'To Do' },
  { value: 'in_progress', label: 'In Progress' },
  { value: 'in_review', label: 'In Review' },
  { value: 'completed', label: 'Completed' },
]

export const FOLLOW_UP_STATUSES = [
  { value: 'todo', label: 'Pending' },
  { value: 'in_progress', label: 'In Progress' },
  { value: 'in_review', label: 'In Review' },
  { value: 'completed', label: 'Completed' },
  { value: 'cancelled', label: 'Cancelled' },
]

export const TASK_PRIORITIES = [
  { value: 'low', label: 'Low' },
  { value: 'medium', label: 'Medium' },
  { value: 'high', label: 'High' },
]

export const TASK_STATUS_LABEL = Object.fromEntries(
  [...FOLLOW_UP_STATUSES, { value: 'failed', label: 'Failed' }].map((s) => [s.value, s.label]),
)

export const TASK_PRIORITY_LABEL = Object.fromEntries(
  TASK_PRIORITIES.map((p) => [p.value, p.label]),
)

export function isTerminalTaskStatus(status) {
  return status === 'completed' || status === 'cancelled'
}

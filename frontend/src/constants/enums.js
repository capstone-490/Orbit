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

export function isValidOptionalNorthAmericanPhone(value) {
  const phone = (value ?? '').trim()
  if (!phone) return true
  if (!/^\+?[\d\s().-]+$/.test(phone)) return false
  let digits = phone.replace(/\D/g, '')
  if (digits.length === 11 && digits.startsWith('1')) digits = digits.slice(1)
  return digits.length === 10 && /^[2-9]\d{2}[2-9]\d{6}$/.test(digits)
}

/**
 * Converts a YYYY-MM-DD <input type="date"> string to a timezone-aware ISO
 * timestamp anchored at 12:00 local time so UTC conversion never shifts dates.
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
  {
    value: 'insurance_education',
    label: 'Insurance Education',
    shortLabel: 'Insurance Education',
  },
  { value: 'financial_needs_analysis', label: 'Financial Needs Analysis', shortLabel: 'FNA' },
  { value: 'financial_plan', label: 'Financial Plan', shortLabel: 'Financial Plan' },
]
export const ONBOARDING_STAGE_MAP = Object.fromEntries(ONBOARDING_STAGES.map((s) => [s.value, s]))

export const CLIENT_STATUSES = [
  { value: 'provisioning', label: 'Provisioning' },
  { value: 'active', label: 'Active' },
  { value: 'inactive', label: 'Inactive' },
  { value: 'archived', label: 'Archived' },
]
export const CLIENT_STATUS_LABEL = Object.fromEntries(
  CLIENT_STATUSES.map((s) => [s.value, s.label]),
)

export const RISK_TOLERANCES = [
  { value: 'conservative', label: 'Conservative' },
  { value: 'moderate', label: 'Moderate' },
  { value: 'aggressive', label: 'Aggressive' },
]
export const RISK_TOLERANCE_LABEL = Object.fromEntries(
  RISK_TOLERANCES.map((r) => [r.value, r.label]),
)

export const GOAL_DURATIONS = [
  {
    value: 'short_term',
    title: 'SHORT-TERM',
    formTitle: 'Short-term goals',
    years: '1–3 years',
    color: 'short',
  },
  {
    value: 'medium_term',
    title: 'MID-RANGE',
    formTitle: 'Mid-range goals',
    years: '3–7 years',
    color: 'medium',
  },
  {
    value: 'long_term',
    title: 'LONG-TERM',
    formTitle: 'Long-term goals',
    years: '7+ years',
    color: 'long',
  },
]
export const GOAL_DURATION_MAP = Object.fromEntries(GOAL_DURATIONS.map((g) => [g.value, g]))

export const PROTECTION_NEED_TYPES = [
  { value: 'debt_repayment', label: 'Debt Repayment' },
  { value: 'income_replacement', label: 'Income Replacement' },
  { value: 'mortgage_repayment', label: 'Mortgage Repayment' },
  { value: 'education_funding', label: 'Education Funding' },
  { value: 'final_expenses', label: 'Final Expenses' },
  { value: 'emergency_fund', label: 'Emergency Fund' },
]
export const PROTECTION_NEED_TYPE_LABEL = Object.fromEntries(
  PROTECTION_NEED_TYPES.map((p) => [p.value, p.label]),
)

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

export const MEETING_STATUSES = [
  { value: 'scheduled', label: 'Scheduled' },
  { value: 'rescheduled', label: 'Rescheduled' },
  { value: 'completed', label: 'Completed' },
  { value: 'no_show', label: 'No Show' },
  { value: 'cancelled', label: 'Cancelled' },
]
export const MEETING_STATUS_LABEL = Object.fromEntries(
  MEETING_STATUSES.map((m) => [m.value, m.label]),
)

export const MEETING_MODES = [
  { value: 'video', label: 'Video' },
  { value: 'phone', label: 'Phone' },
  { value: 'in_person', label: 'In Person' },
]
export const MEETING_MODE_LABEL = Object.fromEntries(MEETING_MODES.map((m) => [m.value, m.label]))

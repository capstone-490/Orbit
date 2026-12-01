// 50% or more AI-generated code
import { API_BASE_URL, withAuthCredentials } from './AuthApi'

// The availability routes are part of the v2 API
export const V2_BASE_URL = API_BASE_URL.replace(/\/api\/v1\/?$/, '/api/v2')

export const VACATION = { preset: 'vacation' }

const JSON_HEADERS = { 'Content-Type': 'application/json' }

async function request(path, options = {}) {
  const response = await fetch(`${V2_BASE_URL}/availability${path}`, withAuthCredentials(options))
  if (!response.ok) {
    const data = await response.json().catch(() => ({}))
    const error = new Error(errorMessage(data.detail))
    error.status = response.status
    throw error
  }
  return response.status === 204 ? null : response.json()
}

// FastAPI sends a string for most errors and a list for validation errors
function errorMessage(detail) {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && typeof detail[0]?.msg === 'string') {
    return detail[0].msg.replace(/^Value error, /, '')
  }
  return 'Unable to update availability. Please try again.'
}

function send(method, path, body) {
  return request(path, {
    method,
    ...(body === undefined ? {} : { headers: JSON_HEADERS, body: JSON.stringify(body) }),
  })
}

// Each date's hours between start and end, grouped by type and hours
export function getAvailability(start, end) {
  const params = new URLSearchParams({ start, end })
  return request(`?${params}`)
}

// The default weekly scheme, or null if the advisor hasn't set one
export async function getDefaultScheme() {
  try {
    return await request('/default')
  } catch (error) {
    if (error.status === 404) return null
    throw error
  }
}

export const saveDefaultScheme = (scheme) => send('PUT', '/default', scheme)
export const setMonth = (month, body) => send('PUT', `/months/${month}`, body)
export const clearMonth = (month) => send('DELETE', `/months/${month}`)
export const setWeek = (date, body) => send('PUT', `/weeks/${date}`, body)
export const clearWeek = (date) => send('DELETE', `/weeks/${date}`)
export const setDay = (date, body) => send('PUT', `/days/${date}`, body)
export const clearDay = (date) => send('DELETE', `/days/${date}`)
export const addBreaks = (date, body) => send('POST', `/days/${date}/breaks`, body)
export const clearBreaks = (date) => send('DELETE', `/days/${date}/breaks`)

// Local YYYY-MM-DD for a Date
export function toDateKey(date) {
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${date.getFullYear()}-${month}-${day}`
}

// 12.5 -> "12:30"
export function formatHours(hours) {
  const whole = Math.floor(hours)
  const minutes = Math.round((hours - whole) * 60)
  return `${whole}:${String(minutes).padStart(2, '0')}`
}

// ---------------------------------------------------------------- schemes

export const WEEKDAYS = [
  'sunday',
  'monday',
  'tuesday',
  'wednesday',
  'thursday',
  'friday',
  'saturday',
]
export const WORK_WEEK = WEEKDAYS.slice(1, 6)

// Weekdays 9-5 with a lunch break, used until the advisor saves their own
export const STARTER_SCHEME = {
  timezone: 'America/New_York',
  blocks: [
    { days: WORK_WEEK, start_time: '09:00', end_time: '12:00' },
    { days: WORK_WEEK, start_time: '12:30', end_time: '17:00' },
  ],
}

function overlaps(ranges) {
  const sorted = [...ranges].sort((a, b) => a.start_time.localeCompare(b.start_time))
  return sorted.some((range, i) => i > 0 && range.start_time < sorted[i - 1].end_time)
}

function rangeError(ranges) {
  if (ranges.some((r) => !r.start_time || !r.end_time || r.end_time <= r.start_time)) {
    return 'Each end time must be after its start time.'
  }
  return null
}

// What's wrong with a weekly scheme, or null if it can be saved
export function schemeError(scheme) {
  if (scheme.blocks.length === 0) return 'Add at least one time block.'
  if (scheme.blocks.some((block) => block.days.length === 0)) {
    return 'Choose at least one day for each time block.'
  }
  const invalidRange = rangeError(scheme.blocks)
  if (invalidRange) return invalidRange
  const clash = WEEKDAYS.some((day) => overlaps(scheme.blocks.filter((b) => b.days.includes(day))))
  return clash ? 'Time blocks on the same day must not overlap.' : null
}

// What's wrong with a day's hours or breaks, or null if they can be saved
export function windowsError(windows) {
  if (windows.length === 0) return 'Add at least one time.'
  return rangeError(windows) ?? (overlaps(windows) ? 'Times must not overlap.' : null)
}

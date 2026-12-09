import { apiRequest } from './client'

export const WEEKDAYS = [
  'sunday',
  'monday',
  'tuesday',
  'wednesday',
  'thursday',
  'friday',
  'saturday',
]

export const WORK_WEEK = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday']

export const STARTER_SCHEME = {
  timezone: 'America/Toronto',
  blocks: [{ days: WORK_WEEK, start_time: '09:00', end_time: '17:00' }],
}

export const VACATION = { preset: 'vacation' }

export function toDateKey(date) {
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

export function formatHours(decimalHour) {
  const totalMinutes = Math.round(decimalHour * 60)
  const hours = Math.floor(totalMinutes / 60) % 24
  const minutes = totalMinutes % 60
  return `${hours}:${String(minutes).padStart(2, '0')}`
}

export function windowsError(windows) {
  if (!Array.isArray(windows) || windows.length === 0) {
    return 'Add at least one time range.'
  }
  const ordered = [...windows].sort((a, b) => a.start_time.localeCompare(b.start_time))
  for (let i = 0; i < ordered.length; i += 1) {
    const { start_time, end_time } = ordered[i]
    if (!start_time || !end_time || end_time <= start_time) {
      return 'End time must be after start time.'
    }
    if (i > 0 && start_time < ordered[i - 1].end_time) {
      return 'Time ranges on the same day must not overlap.'
    }
  }
  return null
}

export function schemeError(scheme) {
  if (!scheme?.blocks || scheme.blocks.length === 0) {
    return 'Add at least one time block.'
  }
  for (const block of scheme.blocks) {
    if (!block.days || block.days.length === 0) {
      return 'Select at least one day for every time block.'
    }
    if (!block.start_time || !block.end_time || block.end_time <= block.start_time) {
      return 'End time must be after start time.'
    }
  }
  for (const day of WEEKDAYS) {
    const dayBlocks = scheme.blocks.filter((block) => block.days.includes(day))
    if (dayBlocks.length > 1) {
      const problem = windowsError(dayBlocks)
      if (problem) return problem
    }
  }
  return null
}

export async function getDefaultScheme({ signal } = {}) {
  try {
    return await apiRequest('/availability/default', { signal })
  } catch (err) {
    if (err.status === 404) return null
    throw err
  }
}

export const saveDefaultScheme = (scheme) =>
  apiRequest('/availability/default', { method: 'PUT', body: scheme })

export const setMonth = (month, body) =>
  apiRequest(`/availability/months/${encodeURIComponent(month)}`, { method: 'PUT', body })

export const clearMonth = (month) =>
  apiRequest(`/availability/months/${encodeURIComponent(month)}`, { method: 'DELETE' })

export const setWeek = (weekDate, body) =>
  apiRequest(`/availability/weeks/${encodeURIComponent(weekDate)}`, { method: 'PUT', body })

export const clearWeek = (weekDate) =>
  apiRequest(`/availability/weeks/${encodeURIComponent(weekDate)}`, { method: 'DELETE' })

export const setDay = (dayDate, body) =>
  apiRequest(`/availability/days/${encodeURIComponent(dayDate)}`, { method: 'PUT', body })

export const clearDay = (dayDate) =>
  apiRequest(`/availability/days/${encodeURIComponent(dayDate)}`, { method: 'DELETE' })

export const addBreaks = (dayDate, body) =>
  apiRequest(`/availability/days/${encodeURIComponent(dayDate)}/breaks`, {
    method: 'POST',
    body,
  })

export const clearBreaks = (dayDate) =>
  apiRequest(`/availability/days/${encodeURIComponent(dayDate)}/breaks`, { method: 'DELETE' })

export const getAvailability = (start, end, { signal } = {}) =>
  apiRequest('/availability', { query: { start, end }, signal })

// 50% or more AI-generated code
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  addBreaks,
  clearBreaks,
  clearDay,
  clearMonth,
  clearWeek,
  formatHours,
  getAvailability,
  getDefaultScheme,
  saveDefaultScheme,
  schemeError,
  setDay,
  setMonth,
  setWeek,
  toDateKey,
  VACATION,
  windowsError,
} from '../api/availability'
import { API_BASE_URL } from '../api/client'

function jsonResponse(body, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: vi.fn().mockResolvedValue(body),
  }
}

describe('Availability helpers & API (v2)', () => {
  let fetchMock

  beforeEach(() => {
    fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('formats dates and decimal hours', () => {
    expect(toDateKey(new Date(2026, 4, 5))).toBe('2026-05-05')
    expect(formatHours(9)).toBe('9:00')
    expect(formatHours(13.5)).toBe('13:30')
  })

  it('validates windows and schemes against empty, reversed, and overlapping ranges', () => {
    expect(windowsError([])).toMatch(/at least one/i)
    expect(windowsError([{ start_time: '12:00', end_time: '11:00' }])).toMatch(/after start/i)
    expect(
      windowsError([
        { start_time: '09:00', end_time: '12:00' },
        { start_time: '11:30', end_time: '14:00' },
      ]),
    ).toMatch(/overlap/i)
    expect(windowsError([{ start_time: '09:00', end_time: '17:00' }])).toBeNull()

    expect(schemeError({ timezone: 'America/Toronto', blocks: [] })).toMatch(/at least one/i)
    expect(
      schemeError({
        timezone: 'America/Toronto',
        blocks: [{ days: [], start_time: '09:00', end_time: '17:00' }],
      }),
    ).toMatch(/at least one day/i)
    expect(
      schemeError({
        timezone: 'America/Toronto',
        blocks: [
          { days: ['monday'], start_time: '09:00', end_time: '12:00' },
          { days: ['monday'], start_time: '11:00', end_time: '15:00' },
        ],
      }),
    ).toMatch(/overlap/i)
    expect(
      schemeError({
        timezone: 'America/Toronto',
        blocks: [{ days: ['monday', 'tuesday'], start_time: '09:00', end_time: '17:00' }],
      }),
    ).toBeNull()
  })

  it('returns null on 404 from getDefaultScheme', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ detail: 'No default scheme is set.' }, 404))
    await expect(getDefaultScheme()).resolves.toBeNull()
  })

  it('calls v2 availability routes for default, month, week, day, breaks, and range', async () => {
    const noContent = { ok: true, status: 204, json: vi.fn() }
    fetchMock.mockResolvedValue(noContent)

    await saveDefaultScheme({
      timezone: 'America/Toronto',
      blocks: [{ days: ['monday'], start_time: '09:00', end_time: '17:00' }],
    })
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/availability/default`,
      expect.objectContaining({ method: 'PUT' }),
    )

    await setMonth('2026-12', VACATION)
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/availability/months/2026-12`,
      expect.objectContaining({ method: 'PUT', body: JSON.stringify(VACATION) }),
    )

    await clearMonth('2026-12')
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/availability/months/2026-12`,
      expect.objectContaining({ method: 'DELETE' }),
    )

    await setWeek('2026-12-07', VACATION)
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/availability/weeks/2026-12-07`,
      expect.objectContaining({ method: 'PUT' }),
    )

    await clearWeek('2026-12-07')
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/availability/weeks/2026-12-07`,
      expect.objectContaining({ method: 'DELETE' }),
    )

    await setDay('2026-12-09', {
      timezone: 'America/Toronto',
      windows: [{ start_time: '10:00', end_time: '15:00' }],
    })
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/availability/days/2026-12-09`,
      expect.objectContaining({ method: 'PUT' }),
    )

    await clearDay('2026-12-09')
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/availability/days/2026-12-09`,
      expect.objectContaining({ method: 'DELETE' }),
    )

    await addBreaks('2026-12-09', {
      timezone: 'America/Toronto',
      windows: [{ start_time: '12:00', end_time: '13:00' }],
    })
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/availability/days/2026-12-09/breaks`,
      expect.objectContaining({ method: 'POST' }),
    )

    await clearBreaks('2026-12-09')
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/availability/days/2026-12-09/breaks`,
      expect.objectContaining({ method: 'DELETE' }),
    )

    fetchMock.mockResolvedValue(jsonResponse([]))
    await expect(getAvailability('2026-12-01', '2026-12-31')).resolves.toEqual([])
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/availability?start=2026-12-01&end=2026-12-31`,
      expect.objectContaining({ method: 'GET' }),
    )
  })
})

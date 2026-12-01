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
  setDay,
  setMonth,
  setWeek,
  toDateKey,
  V2_BASE_URL,
  VACATION,
} from '../services/AvailabilityApi'

const noContent = { ok: true, status: 204 }

describe('AvailabilityApi', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('uses the v2 API', () => {
    expect(V2_BASE_URL).toMatch(/\/api\/v2$/)
  })

  it('loads grouped availability for a date range with credentials', async () => {
    const groups = [{ type: 'default', availability: [[9, 17]], dates: ['2099-12-01'] }]
    fetch.mockResolvedValue({ ok: true, status: 200, json: async () => groups })

    await expect(getAvailability('2099-12-01', '2099-12-31')).resolves.toEqual(groups)
    const [url, options] = fetch.mock.calls[0]
    expect(url).toBe(`${V2_BASE_URL}/availability?start=2099-12-01&end=2099-12-31`)
    expect(options.credentials).toBe('include')
  })

  it('returns null when no default scheme is set', async () => {
    fetch.mockResolvedValue({ ok: false, status: 404, json: async () => ({ detail: 'none' }) })

    await expect(getDefaultScheme()).resolves.toBeNull()
  })

  it('returns the default scheme', async () => {
    const scheme = { timezone: 'America/New_York', blocks: [] }
    fetch.mockResolvedValue({ ok: true, status: 200, json: async () => scheme })

    await expect(getDefaultScheme()).resolves.toEqual(scheme)
  })

  it('rethrows other errors loading the default scheme', async () => {
    fetch.mockResolvedValue({ ok: false, status: 500, json: async () => ({}) })

    await expect(getDefaultScheme()).rejects.toThrow('Unable to update availability')
  })

  it.each([
    [() => saveDefaultScheme({ blocks: [] }), 'PUT', '/default', { blocks: [] }],
    [() => setMonth('2099-12', VACATION), 'PUT', '/months/2099-12', VACATION],
    [() => clearMonth('2099-12'), 'DELETE', '/months/2099-12', undefined],
    [() => setWeek('2099-12-07', VACATION), 'PUT', '/weeks/2099-12-07', VACATION],
    [() => clearWeek('2099-12-07'), 'DELETE', '/weeks/2099-12-07', undefined],
    [() => setDay('2099-12-01', VACATION), 'PUT', '/days/2099-12-01', VACATION],
    [() => clearDay('2099-12-01'), 'DELETE', '/days/2099-12-01', undefined],
    [
      () => addBreaks('2099-12-01', { windows: [] }),
      'POST',
      '/days/2099-12-01/breaks',
      { windows: [] },
    ],
    [() => clearBreaks('2099-12-01'), 'DELETE', '/days/2099-12-01/breaks', undefined],
  ])('sends %#', async (call, method, path, body) => {
    fetch.mockResolvedValue(noContent)

    await expect(call()).resolves.toBeNull()
    const [url, options] = fetch.mock.calls[0]
    expect(url).toBe(`${V2_BASE_URL}/availability${path}`)
    expect(options.method).toBe(method)
    expect(options.body).toBe(body === undefined ? undefined : JSON.stringify(body))
  })

  it('surfaces the API error detail', async () => {
    fetch.mockResolvedValue({
      ok: false,
      status: 422,
      json: async () => ({ detail: 'That period has already ended.' }),
    })

    await expect(setDay('2020-01-01', VACATION)).rejects.toMatchObject({
      message: 'That period has already ended.',
      status: 422,
    })
  })

  it('shows the first validation message', async () => {
    fetch.mockResolvedValue({
      ok: false,
      status: 422,
      json: async () => ({ detail: [{ msg: 'Value error, end_time must be after start_time.' }] }),
    })

    await expect(setDay('2099-12-01', {})).rejects.toThrow('end_time must be after start_time.')
  })

  it('falls back to a generic message when the body is not JSON', async () => {
    fetch.mockResolvedValue({ ok: false, status: 500, json: async () => Promise.reject() })

    await expect(clearDay('2099-12-01')).rejects.toThrow('Unable to update availability')
  })

  it('formats dates and hours', () => {
    expect(toDateKey(new Date(2099, 0, 5))).toBe('2099-01-05')
    expect(formatHours(9)).toBe('9:00')
    expect(formatHours(12.5)).toBe('12:30')
    expect(formatHours(10.25)).toBe('10:15')
  })
})

// 50% or more AI-generated code
// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import {
  addBreaks,
  clearBreaks,
  clearDay,
  clearMonth,
  clearWeek,
  getAvailability,
  getDefaultScheme,
  STARTER_SCHEME,
  saveDefaultScheme,
  schemeError,
  setDay,
  setMonth,
  setWeek,
  toDateKey,
  VACATION,
} from '../api/availability'
import Availability from '../pages/Availability'

vi.mock('../api/availability', async (importOriginal) => {
  const actual = await importOriginal()
  return {
    ...actual,
    addBreaks: vi.fn(),
    clearBreaks: vi.fn(),
    clearDay: vi.fn(),
    clearMonth: vi.fn(),
    clearWeek: vi.fn(),
    getAvailability: vi.fn(),
    getDefaultScheme: vi.fn(),
    saveDefaultScheme: vi.fn(),
    setDay: vi.fn(),
    setMonth: vi.fn(),
    setWeek: vi.fn(),
  }
})

const now = new Date()
const monthKey = toDateKey(new Date(now.getFullYear(), now.getMonth(), 1)).slice(0, 7)
const lastDay = new Date(now.getFullYear(), now.getMonth() + 1, 0)
const editableDay = toDateKey(lastDay)

const SAVED_SCHEME = {
  timezone: 'America/Chicago',
  blocks: [
    {
      days: ['monday', 'tuesday', 'wednesday', 'thursday', 'friday'],
      start_time: '09:00:00',
      end_time: '12:00:00',
    },
  ],
}

function renderPage() {
  return render(<Availability />)
}

async function openDay(key = editableDay) {
  const cell = await screen.findByRole('button', { name: new RegExp(`^${key}:`) })
  fireEvent.click(cell)
  return screen.findByRole('complementary')
}

describe('Availability page', () => {
  beforeEach(() => {
    getDefaultScheme.mockResolvedValue(SAVED_SCHEME)
    getAvailability.mockResolvedValue([
      {
        type: 'normal',
        availability: [
          [9, 12],
          [12.5, 17],
        ],
        dates: [editableDay],
      },
    ])
    for (const fn of [
      addBreaks,
      clearBreaks,
      clearDay,
      clearMonth,
      clearWeek,
      saveDefaultScheme,
      setDay,
      setMonth,
      setWeek,
    ]) {
      fn.mockResolvedValue(null)
    }
  })

  afterEach(() => {
    cleanup()
    vi.clearAllMocks()
  })

  it('loads the default scheme and shows each day in the month', async () => {
    renderPage()
    expect(await screen.findByDisplayValue('Chicago')).toBeInTheDocument()
    expect(screen.getByLabelText('Start of time block 1')).toHaveValue('09:00')
    const cell = await screen.findByRole('button', {
      name: `${editableDay}: 9:00 to 12:00, 12:30 to 17:00`,
    })
    expect(cell).toHaveClass('day-normal')
    expect(getAvailability).toHaveBeenCalledWith(`${monthKey}-01`, editableDay, {
      signal: expect.any(AbortSignal),
    })
  })

  it('starts from weekday 9 to 5 when no default is set', async () => {
    getDefaultScheme.mockResolvedValue(null)
    renderPage()
    expect(await screen.findByLabelText('Start of time block 1')).toHaveValue('09:00')
    expect(screen.getByLabelText('End of time block 1')).toHaveValue('17:00')
  })

  it('saves edited default hours', async () => {
    renderPage()
    const end = await screen.findByLabelText('End of time block 1')
    fireEvent.change(end, { target: { value: '13:00' } })
    fireEvent.click(screen.getByRole('button', { name: 'saturday for time block 1' }))
    fireEvent.click(screen.getByRole('button', { name: 'Save default hours' }))

    await waitFor(() => expect(saveDefaultScheme).toHaveBeenCalled())
    expect(saveDefaultScheme.mock.calls[0][0]).toEqual({
      timezone: 'America/Chicago',
      blocks: [
        {
          days: ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday'],
          start_time: '09:00',
          end_time: '13:00',
        },
      ],
    })
    expect(await screen.findByRole('status')).toHaveTextContent('Default hours saved')
    expect(getAvailability).toHaveBeenCalledTimes(2)
  })

  it('adds and removes time blocks', async () => {
    renderPage()
    await screen.findByLabelText('Start of time block 1')
    fireEvent.click(screen.getByRole('button', { name: 'Add time block' }))
    expect(screen.getByLabelText('Start of time block 2')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Remove time block 2' }))
    expect(screen.queryByLabelText('Start of time block 2')).not.toBeInTheDocument()
  })

  it('does not save overlapping blocks', async () => {
    renderPage()
    await screen.findByLabelText('Start of time block 1')
    fireEvent.click(screen.getByRole('button', { name: 'Add time block' }))
    fireEvent.click(screen.getByRole('button', { name: 'Save default hours' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/must not overlap/i)
    expect(saveDefaultScheme).not.toHaveBeenCalled()
  })

  it('marks a day as vacation', async () => {
    renderPage()
    const panel = await openDay()
    fireEvent.click(within(panel).getByRole('button', { name: 'Vacation day' }))
    await waitFor(() => expect(setDay).toHaveBeenCalledWith(editableDay, VACATION))
    expect(await screen.findByRole('status')).toHaveTextContent('Day marked as vacation')
  })

  it('saves custom hours for a day, prefilled from the calendar', async () => {
    renderPage()
    const panel = await openDay()
    expect(within(panel).getByLabelText('Hours 2 start')).toHaveValue('12:30')
    fireEvent.click(within(panel).getByRole('button', { name: 'Save day' }))
    await waitFor(() =>
      expect(setDay).toHaveBeenCalledWith(editableDay, {
        timezone: 'America/Chicago',
        windows: [
          { start_time: '09:00', end_time: '12:00' },
          { start_time: '12:30', end_time: '17:00' },
        ],
      }),
    )
  })

  it('adds and removes breaks', async () => {
    renderPage()
    let panel = await openDay()
    fireEvent.change(within(panel).getByLabelText('Break 1 start'), { target: { value: '14:00' } })
    fireEvent.change(within(panel).getByLabelText('Break 1 end'), { target: { value: '14:30' } })
    fireEvent.click(within(panel).getByRole('button', { name: 'Add break' }))
    await waitFor(() =>
      expect(addBreaks).toHaveBeenCalledWith(editableDay, {
        timezone: 'America/Chicago',
        windows: [{ start_time: '14:00', end_time: '14:30' }],
      }),
    )
    panel = await openDay()
    fireEvent.click(within(panel).getByRole('button', { name: 'Remove breaks' }))
    await waitFor(() => expect(clearBreaks).toHaveBeenCalledWith(editableDay))
  })

  it('rejects a break that ends before it starts', async () => {
    renderPage()
    const panel = await openDay()
    fireEvent.change(within(panel).getByLabelText('Break 1 end'), { target: { value: '11:00' } })
    fireEvent.click(within(panel).getByRole('button', { name: 'Add break' }))
    expect(within(panel).getByRole('alert')).toHaveTextContent(/end time must be after/i)
    expect(addBreaks).not.toHaveBeenCalled()
  })

  it('resets a day and handles the week', async () => {
    renderPage()
    let panel = await openDay()
    fireEvent.click(within(panel).getByRole('button', { name: 'Reset to default' }))
    await waitFor(() => expect(clearDay).toHaveBeenCalledWith(editableDay))

    panel = await openDay()
    fireEvent.click(within(panel).getByRole('button', { name: 'Vacation week' }))
    await waitFor(() => expect(setWeek).toHaveBeenCalledWith(editableDay, VACATION))

    panel = await openDay()
    fireEvent.click(within(panel).getByRole('button', { name: 'Reset week' }))
    await waitFor(() => expect(clearWeek).toHaveBeenCalledWith(editableDay))

    panel = await openDay()
    fireEvent.click(within(panel).getByRole('button', { name: 'Different hours this week' }))
    fireEvent.click(within(panel).getByRole('button', { name: 'Save week' }))
    await waitFor(() =>
      expect(setWeek).toHaveBeenCalledWith(editableDay, {
        ...STARTER_SCHEME,
        timezone: 'America/Chicago',
      }),
    )
  })

  it('closes the day panel', async () => {
    renderPage()
    const panel = await openDay()
    fireEvent.click(within(panel).getByRole('button', { name: 'Close' }))
    expect(screen.queryByRole('complementary')).not.toBeInTheDocument()
  })

  it('sets, marks and resets the shown month', async () => {
    renderPage()
    await screen.findByLabelText('Start of time block 1')
    fireEvent.click(screen.getByRole('button', { name: 'Vacation month' }))
    await waitFor(() => expect(setMonth).toHaveBeenCalledWith(monthKey, VACATION))

    fireEvent.click(screen.getByRole('button', { name: 'Reset month' }))
    await waitFor(() => expect(clearMonth).toHaveBeenCalledWith(monthKey))

    fireEvent.click(screen.getByRole('button', { name: 'Different hours this month' }))
    fireEvent.click(screen.getByRole('button', { name: /^Save .+ \d{4}$/ }))
    await waitFor(() =>
      expect(setMonth).toHaveBeenCalledWith(monthKey, {
        ...STARTER_SCHEME,
        timezone: 'America/Chicago',
      }),
    )
  })

  it('moves between months', async () => {
    renderPage()
    await screen.findByLabelText('Start of time block 1')
    fireEvent.click(screen.getByRole('button', { name: 'Next month' }))
    await waitFor(() => expect(getAvailability).toHaveBeenCalledTimes(2))
    fireEvent.click(screen.getByRole('button', { name: 'Previous month' }))
    await waitFor(() => expect(getAvailability).toHaveBeenCalledTimes(3))
    expect(getAvailability).toHaveBeenLastCalledWith(`${monthKey}-01`, editableDay, {
      signal: expect.any(AbortSignal),
    })
  })

  it('shows API errors', async () => {
    setDay.mockRejectedValue(new Error('That period has already ended.'))
    renderPage()
    const panel = await openDay()
    fireEvent.click(within(panel).getByRole('button', { name: 'Vacation day' }))
    expect(await screen.findByText('That period has already ended.')).toBeInTheDocument()
  })

  it('shows an error when availability cannot load', async () => {
    getDefaultScheme.mockRejectedValue(new Error('Not authenticated.'))
    renderPage()
    expect(await screen.findByRole('alert')).toHaveTextContent('Not authenticated.')
  })
})

describe('schemeError', () => {
  it('explains what is wrong with a scheme', () => {
    expect(schemeError({ blocks: [] })).toMatch(/at least one time block/i)
    expect(schemeError({ blocks: [{ days: [], start_time: '09:00', end_time: '10:00' }] })).toMatch(
      /at least one day/i,
    )
    expect(
      schemeError({ blocks: [{ days: ['monday'], start_time: '10:00', end_time: '09:00' }] }),
    ).toMatch(/end time must be after/i)
    expect(schemeError(STARTER_SCHEME)).toBeNull()
  })
})

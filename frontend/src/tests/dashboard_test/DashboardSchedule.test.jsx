// 50% or more AI-generated code
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import { getMeetingBriefingNotes } from '../../api/meetings'
import DashboardSchedule from '../../components/dashboard/DashboardSchedule'

vi.mock('../../api/meetings', () => ({
  getMeetingBriefingNotes: vi.fn(),
}))

beforeEach(() => {
  vi.useFakeTimers()
  vi.setSystemTime(new Date('2026-10-29T12:00:00'))
})

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  vi.clearAllMocks()
})

describe('DashboardSchedule Component', () => {
  const mockScheduleData = [
    {
      id: 'meeting-1',
      time: '2026-10-30T09:00:00',
      duration: '45 mins',
      clientName: 'Alice Johnson',
      category: 'Financial Review',
      agenda: 'Quarterly asset assessment',
      completionStatus: 'scheduled',
      locationOrPlatform: 'Google Meet',
    },
    {
      id: 'meeting-2',
      time: '2026-10-30T11:30:00',
      duration: '30 mins',
      clientName: 'Bob Smith',
      category: 'Initial Consultation',
      locationOrPlatform: 'Conference Room B',
      agenda: 'New portfolio setup',
      completionStatus: 'scheduled',
    },
  ]

  test('renders the schedule title and meeting items correctly', () => {
    render(<DashboardSchedule scheduleData={mockScheduleData} />)
    expect(
      screen.getByRole('heading', { name: "Today's Schedule & Consultations" }),
    ).toBeInTheDocument()
    expect(screen.getByText('Alice Johnson')).toBeInTheDocument()
    expect(screen.getByText('Financial Review')).toBeInTheDocument()
    expect(screen.getByText('Bob Smith')).toBeInTheDocument()
    expect(screen.getByText('Initial Consultation')).toBeInTheDocument()
  })

  test('renders meeting times, durations, and agendas', () => {
    render(<DashboardSchedule scheduleData={mockScheduleData} />)
    expect(screen.getAllByText('Oct 30')).toHaveLength(2)
    expect(screen.getByText(/9:00\s*(?:AM|a\.m\.)/i)).toBeInTheDocument()
    expect(screen.getByText(/Quarterly asset assessment/i)).toBeInTheDocument()
    expect(screen.getByText(/11:30\s*(?:AM|a\.m\.)/i)).toBeInTheDocument()
    expect(screen.getByText('30 mins')).toBeInTheDocument()
    expect(screen.getByText(/New portfolio setup/i)).toBeInTheDocument()
  })

  test('derives meeting status from completion state and displays the location', () => {
    render(<DashboardSchedule scheduleData={mockScheduleData} />)
    expect(screen.getAllByText('Scheduled')).toHaveLength(2)
    expect(screen.getByText('Google Meet')).toBeInTheDocument()
    expect(screen.getByText('Conference Room B')).toBeInTheDocument()
  })

  test('renders View Details actions for eligible meetings', () => {
    render(<DashboardSchedule scheduleData={mockScheduleData} />)
    expect(screen.getAllByRole('button', { name: 'View Details' })).toHaveLength(2)
    expect(screen.queryByText('Join Call')).not.toBeInTheDocument()
  })

  test('offers the matching presentation for presentation meetings', () => {
    render(
      <DashboardSchedule
        scheduleData={[
          {
            ...mockScheduleData[0],
            clientId: 'client-1',
            category: 'tax',
          },
        ]}
      />,
    )

    expect(
      screen.getByRole('button', { name: 'Open Tax Education presentation' }),
    ).toBeInTheDocument()
  })

  test('allows viewing details and briefing notes for cancelled meetings', () => {
    getMeetingBriefingNotes.mockReturnValue(new Promise(() => {}))
    const cancelledMeeting = {
      ...mockScheduleData[0],
      id: 'meeting-99',
      completionStatus: 'cancelled',
    }
    render(<DashboardSchedule scheduleData={[cancelledMeeting]} />)
    expect(screen.getByText('Cancelled')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'View Details' }))
    const dialog = screen.getByRole('dialog', { name: 'Meeting Details' })
    expect(dialog).toBeInTheDocument()
    expect(within(dialog).getByText('Alice Johnson')).toBeInTheDocument()
    expect(within(dialog).getByText('Cancelled')).toBeInTheDocument()
    expect(getMeetingBriefingNotes).toHaveBeenCalledWith('meeting-99', {
      signal: expect.any(AbortSignal),
    })
  })

  test('renders the empty schedule message and Calendar link', () => {
    render(<DashboardSchedule scheduleData={[]} />)

    expect(
      screen.getByRole('heading', { name: "Today's Schedule & Consultations" }),
    ).toBeInTheDocument()

    expect(screen.getByText('No meetings this week.')).toBeInTheDocument()

    const calendarLink = screen.getByRole('link', { name: 'Go to Calendar' })
    expect(calendarLink).toHaveAttribute('href', '/calendar')

    expect(document.querySelectorAll('.schedule-item')).toHaveLength(0)
  })

  test('omits a meeting time when the timestamp is invalid', () => {
    render(<DashboardSchedule scheduleData={[{ ...mockScheduleData[0], time: 'not-a-date' }]} />)
    expect(document.querySelector('.meeting-time .item-time')).toBeEmptyDOMElement()
    expect(document.querySelector('.meeting-time .item-date')).toBeEmptyDOMElement()
  })

  test('flags meetings in the past as overdue', () => {
    render(
      <DashboardSchedule
        scheduleData={[
          { ...mockScheduleData[0], id: 'meeting-3', time: '2026-10-29T11:00:00' },
          { ...mockScheduleData[1], id: 'meeting-4', time: '2026-10-29T14:00:00' },
        ]}
      />,
    )
    expect(screen.getByText('Overdue')).toBeInTheDocument()
    expect(document.querySelector('.schedule-item.overdue')).toBeInTheDocument()
    expect(document.querySelectorAll('.schedule-item.overdue')).toHaveLength(1)
  })

  test('does not flag completed meetings in the past as overdue', () => {
    render(
      <DashboardSchedule
        scheduleData={[
          {
            ...mockScheduleData[0],
            time: '2026-10-29T11:00:00',
            completionStatus: 'completed',
          },
        ]}
      />,
    )
    expect(screen.getByText('Completed')).toBeInTheDocument()
    expect(document.querySelector('.schedule-item.overdue')).not.toBeInTheDocument()
  })

  test('does not flag cancelled meetings in the past as overdue', () => {
    render(
      <DashboardSchedule
        scheduleData={[
          {
            ...mockScheduleData[0],
            time: '2026-10-29T11:00:00',
            completionStatus: 'cancelled',
          },
        ]}
      />,
    )
    expect(screen.getByText('Cancelled')).toBeInTheDocument()
    expect(document.querySelector('.schedule-item.overdue')).not.toBeInTheDocument()
  })

  test('opens meeting details with briefing notes for the selected meeting', () => {
    getMeetingBriefingNotes.mockReturnValue(new Promise(() => {}))
    render(<DashboardSchedule scheduleData={mockScheduleData} />)
    const briefingButtons = screen.getAllByRole('button', { name: 'View Details' })
    expect(briefingButtons).toHaveLength(2)
    fireEvent.click(briefingButtons[0])
    const dialog = screen.getByRole('dialog', { name: 'Meeting Details' })
    expect(dialog).toBeInTheDocument()
    expect(within(dialog).getByText('Alice Johnson')).toBeInTheDocument()
    expect(getMeetingBriefingNotes).toHaveBeenCalledWith('meeting-1', {
      signal: expect.any(AbortSignal),
    })
  })
})

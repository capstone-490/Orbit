//Above 50% AI generated

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { listMyBookingLinks } from '../api/advisors'
import { listClients } from '../api/clients'
import {
  createMeeting,
  GOOGLE_AUTHORIZE_URL,
  getGoogleConnectionStatus,
  listMeetings,
} from '../api/meetings'
import MeetingTasks from '../components/MeetingTasks'
import OpenPresentationButton from '../components/OpenPresentationButton'
import { MEETING_MODES } from '../constants/enums'
import { SESSION_TYPES } from '../constants/sessionTypes'
import '../styles/Calendar.css'

// const USE_MOCK = import.meta.env.VITE_USE_MOCK === 'true'

// Calendar layout configuration
const DAY_START_HOUR = 0
const DAY_END_HOUR = 24
const PIXELS_PER_HOUR = 64
const PIXELS_PER_MIN = PIXELS_PER_HOUR / 60
const UPCOMING_WINDOW_DAYS = 30

const BUSY_EVENT_STYLE = {
  label: 'Busy',
  bg: '#EEF0F4',
  bd: '#C9CED8',
  fg: '#414B5D',
  dot: '#697589',
}

const DEFAULT_SESSION_STYLE = {
  label: 'Meeting',
  bg: '#EEF0F4',
  bd: '#C9CED8',
  fg: '#414B5D',
  dot: '#697589',
}

// Date utility functions
const addDays = (date, amount) => {
  const result = new Date(date)
  result.setDate(result.getDate() + amount)
  return result
}

const addMonths = (date, amount) => {
  const result = new Date(date.getFullYear(), date.getMonth() + amount, 1)
  const lastDayOfMonth = new Date(result.getFullYear(), result.getMonth() + 1, 0).getDate()
  result.setDate(Math.min(date.getDate(), lastDayOfMonth))
  return result
}

const startOfDay = (date) => new Date(date.getFullYear(), date.getMonth(), date.getDate())
const startOfWeek = (date) => addDays(startOfDay(date), -date.getDay())
const isSameDay = (firstDate, secondDate) => firstDate.toDateString() === secondDate.toDateString()
const getDayKey = (date) => `${date.getFullYear()}-${date.getMonth() + 1}-${date.getDate()}`
const formatTime = (date) => date.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })
const formatDate = (date, options) => date.toLocaleDateString([], options)
const getMinutesSinceMidnight = (date) => date.getHours() * 60 + date.getMinutes()

const formatDuration = (totalMinutes) => {
  const hours = Math.floor(totalMinutes / 60)
  const minutes = totalMinutes % 60
  return [hours && `${hours}h`, minutes && `${minutes}m`].filter(Boolean).join(' ') || '0m'
}

const toLocalDateInput = (date) => {
  const pad = (n) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

function resolveSessionTypeId(meeting) {
  if (!meeting.category) return null
  if (SESSION_TYPES[meeting.category]) return meeting.category
  const normalized = meeting.category.trim().toLowerCase()
  const match = Object.entries(SESSION_TYPES).find(
    ([key, cfg]) => key.toLowerCase() === normalized || cfg.label.toLowerCase() === normalized,
  )
  return match ? match[0] : null
}

function mapMeetingToAppointment(meeting) {
  const start = new Date(meeting.scheduled_at)
  const end = new Date(meeting.ends_at)
  const minutes = meeting.duration_minutes || Math.max(15, Math.round((end - start) / 60_000))
  const isBusyOnly = !meeting.client_id && meeting.category?.toLowerCase() === 'busy'
  return {
    id: meeting.id,
    clientId: meeting.client_id,
    category: meeting.category,
    kind: isBusyOnly ? 'busy' : 'session',
    typeId: resolveSessionTypeId(meeting),
    title: meeting.title,
    client: meeting.client_display_name || meeting.title,
    start,
    end,
    minutes,
    meetUrl: meeting.meeting_url,
    completionStatus: meeting.completion_status,
    linkedTasks: meeting.linked_tasks ?? [],
  }
}

// Returns the styling configuration for an appointment type
const typeOf = (appointment) => SESSION_TYPES[appointment.typeId] ?? DEFAULT_SESSION_STYLE

// Returns the appointment's display name
const labelOf = (appointment) =>
  SESSION_TYPES[appointment.typeId]?.label ?? (appointment.title || 'Meeting')

// Returns the appropriate styling for busy events or sessions
const styleOf = (appointment) =>
  appointment.kind === 'busy' ? BUSY_EVENT_STYLE : typeOf(appointment)

// Determines which dates should be displayed for each calendar view
function getCalendarRange(view, selectedDate) {
  if (view === 'month') {
    const firstDay = new Date(selectedDate.getFullYear(), selectedDate.getMonth(), 1)
    const lastDay = new Date(selectedDate.getFullYear(), selectedDate.getMonth() + 1, 0)
    return {
      start: startOfWeek(firstDay),
      end: addDays(startOfWeek(lastDay), 7),
    }
  }
  if (view === 'week') {
    const weekStart = startOfWeek(selectedDate)
    return { start: weekStart, end: addDays(weekStart, 7) }
  }
  const dayStart = startOfDay(selectedDate)
  return { start: dayStart, end: addDays(dayStart, 1) }
}

// Heading displayed above the calendar
function getCalendarTitle(view, selectedDate) {
  if (view === 'month') {
    return formatDate(selectedDate, { month: 'long', year: 'numeric' })
  }
  if (view === 'day') {
    return formatDate(selectedDate, {
      weekday: 'long',
      month: 'long',
      day: 'numeric',
      year: 'numeric',
    })
  }
  const weekStart = startOfWeek(selectedDate)
  const weekEnd = addDays(weekStart, 6)
  return `${formatDate(weekStart, { month: 'short', day: 'numeric' })} – ${formatDate(weekEnd, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  })}`
}

function useRefreshTrigger() {
  const [refreshTrigger, setRefreshTrigger] = useState(0)
  const refresh = useCallback(() => setRefreshTrigger((p) => p + 1), [])
  useEffect(() => {
    window.addEventListener('focus', refresh)
    const refreshInterval = setInterval(refresh, 60_000)
    return () => {
      window.removeEventListener('focus', refresh)
      clearInterval(refreshInterval)
    }
  }, [refresh])
  return [refreshTrigger, refresh]
}

function useMeetings(refreshTrigger) {
  const [state, setState] = useState({ allAppointments: [], loading: true, error: null })

  useEffect(() => {
    const controller = new AbortController()
    listMeetings({ limit: 200, signal: controller.signal })
      .then((meetings) => {
        const activeAppointments = meetings
          .filter((m) => m.completion_status !== 'cancelled')
          .map(mapMeetingToAppointment)
          .filter((a) => !Number.isNaN(a.start.getTime()))
        setState({ allAppointments: activeAppointments, loading: false, error: null })
      })
      .catch((error) => {
        if (error.name === 'AbortError') return
        setState((prev) => ({ ...prev, loading: false, error }))
      })
    return () => controller.abort()
  }, [refreshTrigger])

  return state
}

// Displays the calendar as a monthly grid
function MonthView({ date, appts, loading, onPickDay }) {
  const { start, end } = getCalendarRange('month', date)
  const numberOfWeeks = Math.round((end - start) / 864e5 / 7)
  const calendarDays = Array.from({ length: numberOfWeeks * 7 }, (_, index) =>
    addDays(start, index),
  )

  const appointmentsByDay = useMemo(() => {
    const grouped = new Map()
    appts.forEach((appointment) => {
      const dateKey = getDayKey(appointment.start)
      const existing = grouped.get(dateKey) || []
      grouped.set(
        dateKey,
        [...existing, appointment].sort((a, b) => a.start - b.start),
      )
    })
    return grouped
  }, [appts])

  return (
    <div className="grid7">
      {['SUN', 'MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT'].map((dayName) => (
        <div key={dayName} className="dow">
          {dayName}
        </div>
      ))}
      {calendarDays.map((calendarDate) => {
        const dayAppointments = appointmentsByDay.get(getDayKey(calendarDate)) || []
        const isOutsideCurrentMonth = calendarDate.getMonth() !== date.getMonth()
        return (
          <div
            key={getDayKey(calendarDate)}
            className={`cell ${isOutsideCurrentMonth ? 'out' : ''} ${calendarDate.getDay() % 6 === 0 ? 'wknd' : ''}`}
          >
            <button type="button" className="cell-day" onClick={() => onPickDay(calendarDate)}>
              <span className={`num ${isSameDay(calendarDate, new Date()) ? 'today' : ''}`}>
                {calendarDate.getDate()}
              </span>
            </button>
            {loading && !isOutsideCurrentMonth && calendarDate.getDate() % 3 === 0 && (
              <span className="skel" />
            )}
            {dayAppointments.slice(0, 2).map((appointment) => {
              const style = styleOf(appointment)
              const appointmentLabel = appointment.kind === 'busy' ? 'Busy' : appointment.client
              return (
                <span
                  key={appointment.id}
                  className="chip"
                  style={{ background: style.bg, borderColor: style.bd, color: style.fg }}
                  title={`${formatTime(appointment.start)} ${appointmentLabel}`}
                >
                  <i style={{ background: style.dot }} />
                  <span className="chip-label">
                    {formatTime(appointment.start)} {appointmentLabel}
                  </span>
                  {appointment.kind === 'session' && (
                    <OpenPresentationButton
                      clientId={appointment.clientId}
                      meetingType={appointment.category}
                      compact
                    />
                  )}
                </span>
              )
            })}
            {dayAppointments.length > 2 && (
              <span className="more">+{dayAppointments.length - 2} more</span>
            )}
          </div>
        )
      })}
    </div>
  )
}

// Assigns overlapping appointments to separate columns
function layoutAppointments(appointments) {
  const sorted = [...appointments].sort((a, b) => a.start - b.start)
  const positioned = []
  let currentGroup = []
  let currentGroupEnd = 0

  // Finalizes a group and assigns its total column count
  const finalizeGroup = () => {
    const columnCount = Math.max(1, ...currentGroup.map((item) => item.column + 1))
    for (const item of currentGroup) {
      positioned.push({ ...item, columnCount })
    }
    currentGroup = []
  }

  sorted.forEach((appointment) => {
    const startMinutes = getMinutesSinceMidnight(appointment.start)
    const endMinutes = startMinutes + appointment.minutes

    // Start a new group when the previous appointments no longer overlap
    if (currentGroup.length > 0 && startMinutes >= currentGroupEnd) {
      finalizeGroup()
    }
    const occupiedColumns = currentGroup
      .filter((item) => item.endMinutes > startMinutes)
      .map((item) => item.column)
    let availableColumn = 0
    while (occupiedColumns.includes(availableColumn)) availableColumn++
    currentGroup.push({ appointment, startMinutes, endMinutes, column: availableColumn })
    currentGroupEnd = Math.max(currentGroupEnd, endMinutes)
  })
  finalizeGroup()
  return positioned
}

// Displays appointments along a vertical hourly timeline
function TimeGrid({ days, appts, isDay }) {
  const [currentTime, setCurrentTime] = useState(() => new Date())
  useEffect(() => {
    const clockInterval = setInterval(() => setCurrentTime(new Date()), 60_000)
    return () => clearInterval(clockInterval)
  }, [])

  const visibleHours = Array.from(
    { length: DAY_END_HOUR - DAY_START_HOUR },
    (_, index) => DAY_START_HOUR + index,
  )
  const currentTimePosition =
    (getMinutesSinceMidnight(currentTime) - DAY_START_HOUR * 60) * PIXELS_PER_MIN
  const isCurrentTimeVisible =
    currentTimePosition >= 0 &&
    currentTimePosition <= (DAY_END_HOUR - DAY_START_HOUR) * PIXELS_PER_HOUR

  const scrollRef = useRef(null)
  useEffect(() => {
    if (scrollRef.current) scrollRef.current.scrollTop = 8 * PIXELS_PER_HOUR
  }, [])

  return (
    <div className="tg-scroll" ref={scrollRef}>
      <div
        className="tg"
        style={{
          gridTemplateColumns: `56px repeat(${days.length}, minmax(${isDay ? 200 : 110}px, 1fr))`,
        }}
      >
        {!isDay && <div className="tg-head" />}
        {!isDay &&
          days.map((calendarDate) => (
            <div key={getDayKey(calendarDate)} className="tg-head">
              <span className={isSameDay(calendarDate, currentTime) ? 'today' : ''}>
                {formatDate(calendarDate, { weekday: 'short' })} {calendarDate.getDate()}
              </span>
            </div>
          ))}
        <div className="gutter">
          {visibleHours.map((hour) => (
            <span key={hour} style={{ height: PIXELS_PER_HOUR }}>
              {hour % 12 || 12} {hour < 12 ? 'AM' : 'PM'}
            </span>
          ))}
        </div>
        {days.map((calendarDate) => {
          const dayAppointments = layoutAppointments(
            appts.filter((appointment) => isSameDay(appointment.start, calendarDate)),
          )
          return (
            <div
              key={getDayKey(calendarDate)}
              className="col"
              style={{ height: visibleHours.length * PIXELS_PER_HOUR }}
            >
              {dayAppointments.map(({ appointment, startMinutes, column, columnCount }) => {
                const style = styleOf(appointment)
                return (
                  <div
                    key={appointment.id}
                    className="ev"
                    style={{
                      top: (startMinutes - DAY_START_HOUR * 60) * PIXELS_PER_MIN,
                      height: Math.max(20, appointment.minutes * PIXELS_PER_MIN - 2),
                      left: `${(column / columnCount) * 100}%`,
                      width: `calc(${100 / columnCount}% - 4px)`,
                      background: style.bg,
                      borderColor: style.dot,
                      color: style.fg,
                    }}
                  >
                    <b>{appointment.kind === 'busy' ? 'Busy' : appointment.client}</b>
                    <span>
                      {formatTime(appointment.start)}
                      {appointment.kind === 'session' && ` · ${labelOf(appointment)}`}
                    </span>
                    {isDay && appointment.meetUrl && (
                      <a href={appointment.meetUrl} target="_blank" rel="noreferrer">
                        Join Meet
                      </a>
                    )}
                    {appointment.kind === 'session' && (
                      <OpenPresentationButton
                        clientId={appointment.clientId}
                        meetingType={appointment.category}
                        compact
                        className="calendar-event-presentation"
                      />
                    )}
                  </div>
                )
              })}
              {isSameDay(calendarDate, currentTime) && isCurrentTimeVisible && (
                <div className="now" style={{ top: currentTimePosition }}>
                  {isDay && <em>NOW</em>}
                </div>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}

function NewMeetingModal({ defaultDate, googleConnected, onClose, onCreated }) {
  const [clients, setClients] = useState([])
  const [title, setTitle] = useState('')
  const [clientId, setClientId] = useState('')
  const [dateStr, setDateStr] = useState(() => toLocalDateInput(defaultDate))
  const [timeStr, setTimeStr] = useState('10:00')
  const [durationMinutes, setDurationMinutes] = useState(45)
  const [meetingMode, setMeetingMode] = useState('video')
  const [category, setCategory] = useState('')
  const [agenda, setAgenda] = useState('')
  const [createGoogleMeet, setCreateGoogleMeet] = useState(Boolean(googleConnected))
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    listClients({ limit: 200, signal: controller.signal })
      .then(setClients)
      .catch(() => {})
    return () => controller.abort()
  }, [])

  useEffect(() => {
    const handleKeyDown = (event) => {
      if (event.key === 'Escape' && !saving) onClose()
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [onClose, saving])

  const handleSubmit = async (event) => {
    event.preventDefault()
    setError('')

    const start = new Date(`${dateStr}T${timeStr}:00`)
    if (Number.isNaN(start.getTime())) {
      setError('Please enter a valid start date and time.')
      return
    }
    const end = new Date(start.getTime() + Number(durationMinutes) * 60_000)

    setSaving(true)
    try {
      await createMeeting({
        title: title.trim(),
        start_at: start.toISOString(),
        end_at: end.toISOString(),
        client_id: clientId || null,
        meeting_mode: meetingMode,
        category: category || null,
        agenda: agenda.trim() || null,
        is_busy: true,
        create_google_meet: meetingMode === 'video' && Boolean(googleConnected) && createGoogleMeet,
      })
      onCreated()
      onClose()
    } catch (err) {
      if (err.status === 409) {
        setError('This time slot overlaps with an existing meeting or booking.')
      } else {
        setError(err.message || 'Unable to create meeting.')
      }
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="modal-backdrop">
      <button
        type="button"
        aria-label="Close new meeting dialog"
        disabled={saving}
        onClick={onClose}
        style={{
          position: 'absolute',
          inset: 0,
          background: 'transparent',
          border: 'none',
          padding: 0,
          cursor: 'default',
        }}
      />
      <form
        className="calendar-meeting-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="new-meeting-title"
        style={{ position: 'relative', zIndex: 1 }}
        onSubmit={(e) => void handleSubmit(e)}
      >
        <div className="modal-heading">
          <h2 id="new-meeting-title">New Meeting</h2>
          <button type="button" onClick={onClose} disabled={saving} aria-label="Close">
            ×
          </button>
        </div>

        <label>
          Title *
          <input
            type="text"
            required
            maxLength={200}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Portfolio Review"
          />
        </label>

        <label>
          Client (optional)
          <select value={clientId} onChange={(e) => setClientId(e.target.value)}>
            <option value="">No client assigned</option>
            {clients.map((c) => (
              <option key={c.id} value={c.id}>
                {c.display_name}
              </option>
            ))}
          </select>
        </label>

        <div className="form-grid">
          <label>
            Date *
            <input
              type="date"
              required
              value={dateStr}
              onChange={(e) => setDateStr(e.target.value)}
            />
          </label>
          <label>
            Start time *
            <input
              type="time"
              required
              value={timeStr}
              onChange={(e) => setTimeStr(e.target.value)}
            />
          </label>
          <label>
            Duration (minutes)
            <select
              value={durationMinutes}
              onChange={(e) => setDurationMinutes(Number(e.target.value))}
            >
              {[15, 30, 45, 60, 90].map((m) => (
                <option key={m} value={m}>
                  {m} min
                </option>
              ))}
            </select>
          </label>
          <label>
            Mode
            <select value={meetingMode} onChange={(e) => setMeetingMode(e.target.value)}>
              {MEETING_MODES.map(({ value, label }) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
        </div>

        <label>
          Session Type
          <select value={category} onChange={(e) => setCategory(e.target.value)}>
            <option value="">General</option>
            {Object.entries(SESSION_TYPES).map(([key, st]) => (
              <option key={key} value={key}>
                {st.label}
              </option>
            ))}
          </select>
        </label>

        <label>
          Agenda
          <textarea
            maxLength={5000}
            value={agenda}
            onChange={(e) => setAgenda(e.target.value)}
            placeholder="Discussion topics..."
          />
        </label>

        {meetingMode === 'video' && googleConnected && (
          <label className="checkbox-field">
            <input
              type="checkbox"
              checked={createGoogleMeet}
              onChange={(e) => setCreateGoogleMeet(e.target.checked)}
            />
            Generate Google Meet link &amp; calendar invite
          </label>
        )}

        {error && <p role="alert">{error}</p>}

        <div className="modal-actions">
          <button type="button" className="btn" onClick={onClose} disabled={saving}>
            Cancel
          </button>
          <button type="submit" className="btn primary" disabled={saving}>
            {saving ? 'Scheduling...' : 'Create Meeting'}
          </button>
        </div>
      </form>
    </div>
  )
}

// Main calendar page
export default function Calendar() {
  const [view, setView] = useState('month')
  const [selectedDate, setSelectedDate] = useState(() => new Date())
  const [showNewMeeting, setShowNewMeeting] = useState(false)
  const [refreshTrigger, retry] = useRefreshTrigger()
  const { allAppointments, loading, error } = useMeetings(refreshTrigger)

  const { start: rangeStart, end: rangeEnd } = useMemo(
    () => getCalendarRange(view, selectedDate),
    [view, selectedDate],
  )
  const appointments = useMemo(
    () => allAppointments.filter((appt) => appt.start < rangeEnd && appt.end > rangeStart),
    [allAppointments, rangeStart, rangeEnd],
  )

  const { bookedThisMonth: monthlyBookingCount, upcoming: upcomingSessions } = useMemo(() => {
    const now = new Date()
    const monthStart = new Date(now.getFullYear(), now.getMonth(), 1)
    const nextMonthStart = new Date(now.getFullYear(), now.getMonth() + 1, 1)
    const upcomingEnd = addDays(startOfDay(now), UPCOMING_WINDOW_DAYS + 1)
    const sessions = allAppointments.filter((a) => a.kind === 'session')
    return {
      bookedThisMonth: sessions.filter((a) => a.start >= monthStart && a.start < nextMonthStart)
        .length,
      upcoming: sessions
        .filter((a) => a.start >= now && a.start < upcomingEnd)
        .sort((a, b) => a.start - b.start)
        .slice(0, 4),
    }
  }, [allAppointments])

  // Calculate session statistics for the currently loaded range

  const sessionStats = useMemo(() => {
    const sessions = appointments.filter((a) => a.kind === 'session')
    return {
      count: sessions.length,
      totalMinutes: sessions.reduce((total, a) => total + a.minutes, 0),
    }
  }, [appointments])

  // Check whether the Google Calendar account is connected
  const [googleStatus, setGoogleStatus] = useState(null)
  useEffect(() => {
    const controller = new AbortController()
    getGoogleConnectionStatus({ signal: controller.signal })
      .then(setGoogleStatus)
      .catch(() => setGoogleStatus(null))
    return () => controller.abort()
  }, [refreshTrigger])

  const needsGoogleReconnect =
    error?.status === 409 || (googleStatus !== null && !googleStatus.connected)

  const [bookingLinks, setBookingLinks] = useState([])
  const [selectedToken, setSelectedToken] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    listMyBookingLinks({ signal: controller.signal })
      .then((links) => {
        setBookingLinks(links)
        if (links.length > 0) {
          setSelectedToken((prev) =>
            links.some((l) => l.public_token === prev) ? prev : links[0].public_token,
          )
        }
      })
      .catch(() => {})
    return () => controller.abort()
  }, [])

  const activeToken = selectedToken || bookingLinks[0]?.public_token || ''
  const bookingUrl = activeToken
    ? `${window.location.origin}/book-meeting/${encodeURIComponent(activeToken)}`
    : ''

  const [copyStatus, setCopyStatus] = useState('idle')
  const copyResetTimer = useRef(null)
  useEffect(() => () => clearTimeout(copyResetTimer.current), [])

  const copyBookingLink = () => {
    const showStatus = (status) => {
      setCopyStatus(status)
      clearTimeout(copyResetTimer.current)
      copyResetTimer.current = setTimeout(() => setCopyStatus('idle'), 2000)
    }
    if (!bookingUrl || !navigator.clipboard?.writeText) {
      showStatus('failed')
      return
    }
    navigator.clipboard
      .writeText(bookingUrl)
      .then(() => showStatus('copied'))
      .catch(() => showStatus('failed'))
  }

  const navigateCalendar = (direction) =>
    setSelectedDate((currentDate) =>
      view === 'month'
        ? addMonths(currentDate, direction)
        : addDays(currentDate, direction * (view === 'week' ? 7 : 1)),
    )

  const handleDaySelection = (date) => {
    setSelectedDate(date)
    setView('day')
  }

  return (
    <div className="cal-page">
      <header className="top">
        <div>
          <h1>Calendar</h1>
          <p>Your meetings, educational sessions, and one public booking link for clients.</p>
        </div>
        <div className="actions">
          <button
            type="button"
            className="btn"
            onClick={copyBookingLink}
            disabled={!bookingUrl}
            aria-live="polite"
          >
            {copyStatus === 'copied'
              ? 'Copied!'
              : copyStatus === 'failed'
                ? "Couldn't copy"
                : 'Copy booking link'}
          </button>
          <button type="button" className="btn primary" onClick={() => setShowNewMeeting(true)}>
            + New meeting
          </button>
        </div>
      </header>

      <div className="card link">
        <div>
          <small>PUBLIC BOOKING LINK</small>{' '}
          {bookingUrl ? (
            <a href={bookingUrl}>{bookingUrl}</a>
          ) : (
            <span>No active booking link configured</span>
          )}
          {bookingLinks.length > 1 && (
            <select
              aria-label="Select booking link type"
              value={activeToken}
              onChange={(e) => setSelectedToken(e.target.value)}
              style={{ marginLeft: 8 }}
            >
              {bookingLinks.map((link) => (
                <option key={link.id} value={link.public_token}>
                  {link.meeting_type_title} ({link.duration_minutes}m)
                </option>
              ))}
            </select>
          )}
          <p>
            Clients can book portfolio reviews, planning sessions, and quick check-ins directly.
          </p>
        </div>
        <span className="pill">
          {bookingLinks.length || Object.keys(SESSION_TYPES).length} Session types
          {!loading && ` · ${monthlyBookingCount} Booked this month`}
        </span>
      </div>

      <div className="card toolbar">
        <div className="nav">
          <button type="button" aria-label="Previous" onClick={() => navigateCalendar(-1)}>
            ‹
          </button>
          <h2>{getCalendarTitle(view, selectedDate)}</h2>
          <button type="button" aria-label="Next" onClick={() => navigateCalendar(1)}>
            ›
          </button>
          <button type="button" className="today-btn" onClick={() => setSelectedDate(new Date())}>
            Today
          </button>
        </div>
        <div className="seg" role="tablist">
          {['month', 'week', 'day'].map((calendarView) => (
            <button
              type="button"
              key={calendarView}
              role="tab"
              aria-selected={view === calendarView}
              className={view === calendarView ? 'on' : ''}
              onClick={() => setView(calendarView)}
            >
              {calendarView[0].toUpperCase() + calendarView.slice(1)}
            </button>
          ))}
        </div>
      </div>

      <div className="layout">
        <div className="card cal">
          {needsGoogleReconnect && (
            <div className="banner">
              Connect Google Calendar to generate Google Meet links and sync events.{' '}
              <button
                type="button"
                onClick={() => {
                  window.location.href = GOOGLE_AUTHORIZE_URL
                }}
              >
                Connect
              </button>
            </div>
          )}
          {error && error.status !== 409 && (
            <div className="banner">
              Couldn&apos;t load appointments.{' '}
              <button type="button" onClick={retry}>
                Retry
              </button>
            </div>
          )}
          {view === 'day' && (
            <div className="day-head">
              <div className="day-title">
                <div className="day-badge">
                  <small>{formatDate(selectedDate, { weekday: 'short' }).toUpperCase()}</small>
                  <b>{selectedDate.getDate()}</b>
                </div>
                <div>
                  <h2>
                    {formatDate(selectedDate, {
                      weekday: 'long',
                      month: 'long',
                      day: 'numeric',
                      year: 'numeric',
                    })}
                  </h2>
                  <p>
                    {loading
                      ? 'Loading...'
                      : sessionStats.count === 0
                        ? 'No scheduled appointments'
                        : `${sessionStats.count} scheduled appointment${sessionStats.count === 1 ? '' : 's'} · ${formatDuration(sessionStats.totalMinutes)} meeting time`}
                  </p>
                </div>
              </div>
            </div>
          )}
          {view === 'month' && (
            <MonthView
              date={selectedDate}
              appts={appointments}
              loading={loading}
              onPickDay={handleDaySelection}
            />
          )}
          {view === 'week' && (
            <TimeGrid
              days={Array.from({ length: 7 }, (_, index) =>
                addDays(startOfWeek(selectedDate), index),
              )}
              appts={appointments}
            />
          )}
          {view === 'day' && (
            <TimeGrid days={[startOfDay(selectedDate)]} appts={appointments} isDay />
          )}
          {loading && view !== 'day' && <div className="loading">Loading...</div>}
        </div>

        <aside>
          <div className="card side">
            <h3>
              Upcoming{' '}
              <span className="pill">
                {upcomingSessions.length} {upcomingSessions.length === 1 ? 'SESSION' : 'SESSIONS'}
              </span>
            </h3>
            {loading && <p className="muted">Loading...</p>}
            {!loading && upcomingSessions.length === 0 && (
              <p className="muted">Nothing scheduled.</p>
            )}
            {upcomingSessions.map((appointment) => {
              const style = typeOf(appointment)
              return (
                <div
                  key={appointment.id}
                  className="up"
                  style={{ background: style.bg, borderLeftColor: style.dot }}
                >
                  <div>
                    <b>{labelOf(appointment)}</b>
                  </div>
                  <div>{appointment.client}</div>
                  <small style={{ color: style.fg }}>
                    {formatDate(appointment.start, { weekday: 'short', day: 'numeric' })} ·{' '}
                    {formatTime(appointment.start)} · {appointment.minutes}m
                  </small>
                  {appointment.meetUrl && (
                    <a
                      className="meet-btn"
                      href={appointment.meetUrl}
                      target="_blank"
                      rel="noreferrer"
                      style={{ color: style.fg, borderColor: style.bd }}
                    >
                      Join Meet
                    </a>
                  )}
                  <OpenPresentationButton
                    clientId={appointment.clientId}
                    meetingType={appointment.category}
                  />
                  <MeetingTasks tasks={appointment.linkedTasks} />
                </div>
              )
            })}
          </div>

          <div className="card side">
            <h3>Session types</h3>
            {Object.values(SESSION_TYPES).map((sessionType) => (
              <div
                key={sessionType.label}
                className="st"
                style={{ background: sessionType.bg, borderColor: sessionType.bd }}
              >
                <div>
                  <b style={{ color: sessionType.fg }}>
                    <i style={{ background: sessionType.dot }} />
                    {sessionType.label}
                  </b>
                  <span className="tag" style={{ color: sessionType.fg }}>
                    {sessionType.minutes} min
                  </span>
                </div>
              </div>
            ))}
          </div>
        </aside>
      </div>

      {showNewMeeting && (
        <NewMeetingModal
          defaultDate={selectedDate}
          googleConnected={Boolean(googleStatus?.connected)}
          onClose={() => setShowNewMeeting(false)}
          onCreated={retry}
        />
      )}
    </div>
  )
}

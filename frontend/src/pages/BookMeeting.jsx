// Substantial AI assistance used; verified with frontend tests and production build.
import { DayPicker } from '@daypicker/react'
import '@daypicker/react/style.css'
import { useEffect, useMemo, useRef, useState } from 'react'
import {
  FiAlertCircle,
  FiArrowLeft,
  FiArrowRight,
  FiCalendar,
  FiCheck,
  FiClock,
  FiCopy,
  FiEdit2,
  FiRefreshCw,
  FiShield,
  FiUser,
  FiXCircle,
  FiZap,
} from 'react-icons/fi'
import { useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import {
  acquireSlotHold,
  cancelPublicBooking,
  confirmBooking,
  getMonthlyAvailability,
  reschedulePublicBooking,
} from '../api/publicBooking'
import orbitLogo from '../assets/orbit-logo.png'
import AnimatedOrbitBackground from '../components/AnimatedOrbitBackground/AnimatedOrbitBackground'
import BookingSteps from '../components/booking/BookingSteps'
import BookingTabs from '../components/booking/BookingTabs'
import { getBrowserTimezone, isValidOptionalNorthAmericanPhone } from '../constants/enums'
import '../styles/BookMeeting.css'

const BOOKING_STEP_TITLES = ['Date & Time', 'Details']
const STEPS = { dateTime: 1, details: 2, confirmed: 3 }

const COMMON_TIMEZONES = [
  'America/Toronto',
  'America/Vancouver',
  'America/Edmonton',
  'America/Winnipeg',
  'America/Halifax',
  'America/St_Johns',
  'America/New_York',
  'America/Chicago',
  'America/Denver',
  'America/Los_Angeles',
  'UTC',
]

const MEETING_MODE_LABELS = {
  video: 'Video consultation',
  phone: 'Phone call',
  in_person: 'In-person meeting',
}

function generateIdempotencyKey() {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  return `hold-${Date.now()}-${Math.random().toString(36).slice(2, 12)}`
}

function toCalendarDateKey(date) {
  const y = date.getFullYear()
  const m = String(date.getMonth() + 1).padStart(2, '0')
  const d = String(date.getDate()).padStart(2, '0')
  return `${y}-${m}-${d}`
}

function formatSlotTime(isoString, timeZone) {
  const date = new Date(isoString)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleTimeString('en-US', {
    hour: 'numeric',
    minute: '2-digit',
    hour12: true,
    timeZone,
  })
}

function formatSlotDateTime(isoString, timeZone) {
  const date = new Date(isoString)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleString('en-US', {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
    hour12: true,
    timeZone,
  })
}

function formatCountdown(totalSeconds) {
  const clamped = Math.max(0, totalSeconds)
  const minutes = Math.floor(clamped / 60)
  const seconds = clamped % 60
  return `${minutes}:${String(seconds).padStart(2, '0')}`
}

function HoldCountdownBanner({ holdExpiresAt, onExpired }) {
  const [nowMs, setNowMs] = useState(() => Date.now())
  const expiredNotifiedRef = useRef(false)
  const expiresMs = Date.parse(holdExpiresAt)

  useEffect(() => {
    if (Number.isNaN(expiresMs)) return undefined

    const timer = setInterval(() => {
      const current = Date.now()
      setNowMs(current)
      if (current >= expiresMs && !expiredNotifiedRef.current) {
        expiredNotifiedRef.current = true
        onExpired?.()
      }
    }, 1000)

    return () => clearInterval(timer)
  }, [expiresMs, onExpired])

  const remainingSeconds = Number.isNaN(expiresMs)
    ? 0
    : Math.max(0, Math.ceil((expiresMs - nowMs) / 1000))
  const isLow = remainingSeconds > 0 && remainingSeconds <= 60

  return (
    <div
      className={`booking-notice${remainingSeconds === 0 ? ' booking-error' : ''}`}
      role="status"
      aria-live="polite"
      style={isLow ? { borderColor: '#d97706', color: '#92400e' } : undefined}
    >
      <FiClock aria-hidden="true" />
      <span>
        {remainingSeconds > 0
          ? `Slot reserved for ${formatCountdown(remainingSeconds)}. Complete your details before the hold expires.`
          : 'Your reservation hold has expired. Please select a new time slot.'}
      </span>
    </div>
  )
}

function extractPublicToken(rawInput) {
  const trimmed = rawInput.trim()
  if (!trimmed) return { token: '', error: 'Please enter a booking link or token.' }

  if (/^https?:\/\//i.test(trimmed) || trimmed.includes('/')) {
    try {
      const url = new URL(trimmed, window.location.origin)
      const queryToken = url.searchParams.get('token')?.trim()
      if (queryToken) return { token: queryToken, error: '' }

      const match = url.pathname.match(/\/book-meeting\/([^/]+)\/?$/)
      if (match?.[1]) {
        return { token: decodeURIComponent(match[1]), error: '' }
      }
      return {
        token: '',
        error:
          'This URL does not contain a booking token. Paste a link like /book-meeting/<token> or the token itself.',
      }
    } catch {
      return { token: '', error: 'Invalid booking link format.' }
    }
  }

  return { token: trimmed, error: '' }
}

function MonthlySlotPicker({
  availability,
  loading,
  error,
  monthCursor,
  onMonthChange,
  selectedDate,
  onSelectDate,
  selectedSlot,
  onSelectSlot,
  viewerTimezone,
  timezoneOptions,
  onChangeTimezone,
  onRetry,
}) {
  const daysByKey = useMemo(() => {
    const map = new Map()
    for (const day of availability?.days ?? []) {
      map.set(day.calendar_date, day)
    }
    return map
  }, [availability])

  const selectedDateKey = selectedDate ? toCalendarDateKey(selectedDate) : ''
  const selectedDaySummary = selectedDateKey ? daysByKey.get(selectedDateKey) : null
  const availableSlots = selectedDaySummary?.slots ?? []

  const todayStart = useMemo(() => {
    const now = new Date()
    return new Date(now.getFullYear(), now.getMonth(), now.getDate())
  }, [])

  const isDateDisabled = (date) => {
    if (date < todayStart) return true
    if (loading || !availability) return false
    const entry = daysByKey.get(toCalendarDateKey(date))
    return !entry || entry.total_available_slots === 0
  }

  return (
    <div className="date-time-grid">
      <div className="calendar-card">
        <DayPicker
          mode="single"
          month={monthCursor}
          onMonthChange={(nextMonth) => {
            onMonthChange(nextMonth)
            onSelectDate(undefined)
            onSelectSlot(null)
          }}
          selected={selectedDate}
          onSelect={(date) => {
            onSelectDate(date)
            onSelectSlot(null)
          }}
          disabled={isDateDisabled}
          startMonth={todayStart}
        />
        <div className="timezone-row">
          <div>
            <FiClock aria-hidden="true" />
            <label htmlFor="booking-timezone">Time zone</label>
          </div>
          <select
            id="booking-timezone"
            value={viewerTimezone}
            onChange={(e) => {
              onChangeTimezone(e.target.value)
              onSelectDate(undefined)
              onSelectSlot(null)
            }}
          >
            {timezoneOptions.map((tz) => (
              <option key={tz} value={tz}>
                {tz}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="time-card">
        <div className="time-card-header">
          <strong>
            {selectedDate
              ? selectedDate.toLocaleDateString('en-US', {
                  weekday: 'long',
                  month: 'long',
                  day: 'numeric',
                })
              : 'Select a date'}
          </strong>
          {selectedDate && !loading && !error && (
            <span>
              {availableSlots.length} {availableSlots.length === 1 ? 'slot' : 'slots'} free
            </span>
          )}
        </div>

        {loading && <p role="status">Loading available times...</p>}

        {!loading && error && (
          <div className="booking-error" role="alert">
            <p>{error}</p>
            <button type="button" className="back-button" onClick={onRetry}>
              <FiRefreshCw aria-hidden="true" /> Try again
            </button>
          </div>
        )}

        {!loading && !error && !selectedDate && (
          <p>Select an available date on the calendar to view open time slots.</p>
        )}

        {!loading && !error && selectedDate && availableSlots.length === 0 && (
          <p>No available slots on this date. Please select another day.</p>
        )}

        {!loading && !error && selectedDate && availableSlots.length > 0 && (
          <>
            <p>Select your preferred start time:</p>
            <div className="time-slots">
              {availableSlots.map((slot) => {
                const isSelected = selectedSlot?.start_at === slot.start_at
                return (
                  <button
                    key={slot.start_at}
                    type="button"
                    className={isSelected ? 'selected' : ''}
                    onClick={() => onSelectSlot(slot)}
                  >
                    {formatSlotTime(slot.start_at, viewerTimezone)}
                    {isSelected && <FiCheck aria-hidden="true" />}
                  </button>
                )
              })}
            </div>
            <div className="booking-notice">
              <FiZap aria-hidden="true" />
              <span>
                Selecting Continue places a temporary hold while you enter your contact details.
              </span>
            </div>
          </>
        )}
      </div>
    </div>
  )
}

export default function BookMeeting() {
  const navigate = useNavigate()
  const location = useLocation()
  const { publicToken: routeToken } = useParams()
  const [searchParams, setSearchParams] = useSearchParams()

  const initialToken = (routeToken || searchParams.get('token') || '').trim()
  const initialCancelToken = (() => {
    const hashParams = new URLSearchParams(location.hash.replace(/^#/, ''))
    return (hashParams.get('cancel_token') || searchParams.get('cancel_token') || '').trim()
  })()
  const initialMode =
    searchParams.get('action') === 'manage' || (!initialToken && initialCancelToken)
      ? 'manage'
      : 'book'

  const [publicToken, setPublicToken] = useState(initialToken)
  const [tokenDraft, setTokenDraft] = useState(initialToken)
  const [mode, setMode] = useState(initialMode)
  const [manageTab, setManageTab] = useState(initialToken ? 'reschedule' : 'cancel')

  const [viewerTimezone, setViewerTimezone] = useState(getBrowserTimezone)
  const timezoneOptions = useMemo(
    () => Array.from(new Set([viewerTimezone, ...COMMON_TIMEZONES])),
    [viewerTimezone],
  )

  const [monthCursor, setMonthCursor] = useState(() => {
    const now = new Date()
    return new Date(now.getFullYear(), now.getMonth(), 1)
  })
  const [availabilityTick, setAvailabilityTick] = useState(0)
  const [availabilityState, setAvailabilityState] = useState({
    requestKey: null,
    data: null,
    error: '',
  })

  // Booking flow state
  const [currentStep, setCurrentStep] = useState(STEPS.dateTime)
  const [selectedDate, setSelectedDate] = useState(undefined)
  const [selectedSlot, setSelectedSlot] = useState(null)
  const [holdIdempotencyKey, setHoldIdempotencyKey] = useState('')
  const [acquiringHold, setAcquiringHold] = useState(false)
  const [holdError, setHoldError] = useState('')
  const [activeHold, setActiveHold] = useState(null)
  const [holdExpired, setHoldExpired] = useState(false)
  const [tokenInputError, setTokenInputError] = useState('')

  // Prospect details form
  const [formData, setFormData] = useState({
    firstName: '',
    lastName: '',
    email: '',
    phone: '',
    companyName: '',
    meetingTopic: '',
    prospectNotes: '',
  })
  const [confirming, setConfirming] = useState(false)
  const [confirmError, setConfirmError] = useState('')
  const [confirmedBooking, setConfirmedBooking] = useState(null)
  const [copyStatus, setCopyStatus] = useState('idle')

  // Self-service manage state (reschedule / cancel)
  const [cancelTokenInput, setCancelTokenInput] = useState(initialCancelToken)
  const [cancelReason, setCancelReason] = useState('')
  const [rescheduleDate, setRescheduleDate] = useState(undefined)
  const [rescheduleSlot, setRescheduleSlot] = useState(null)
  const [manageSubmitting, setManageSubmitting] = useState(false)
  const [manageError, setManageError] = useState('')
  const [manageResult, setManageResult] = useState(null)
  const manageConfirmationRef = useRef(null)
  const manageConfirmationDoneRef = useRef(null)

  useEffect(() => {
    const hashParams = new URLSearchParams(location.hash.replace(/^#/, ''))
    const hasHashToken = hashParams.has('cancel_token')
    const hasQueryToken = searchParams.has('cancel_token')
    if (!hasQueryToken && !hasHashToken) return

    const nextParams = new URLSearchParams(searchParams)
    nextParams.delete('cancel_token')

    if (hasHashToken) {
      hashParams.delete('cancel_token')
      const nextHash = hashParams.toString()
      const nextQuery = nextParams.toString()
      const cleanUrl = `${location.pathname}${nextQuery ? `?${nextQuery}` : ''}${nextHash ? `#${nextHash}` : ''}`
      window.history.replaceState(window.history.state, '', cleanUrl)
    }

    if (hasQueryToken) {
      setSearchParams(nextParams, { replace: true })
    }
  }, [location.hash, location.pathname, searchParams, setSearchParams])

  const currentAvailabilityKey = publicToken
    ? `${publicToken}|${monthCursor.getFullYear()}|${monthCursor.getMonth() + 1}|${viewerTimezone}|${availabilityTick}`
    : null

  useEffect(() => {
    if (!publicToken || !currentAvailabilityKey) return undefined
    const controller = new AbortController()

    getMonthlyAvailability(publicToken, {
      year: monthCursor.getFullYear(),
      month: monthCursor.getMonth() + 1,
      viewer_timezone: viewerTimezone,
      signal: controller.signal,
    })
      .then((data) => {
        setAvailabilityState({
          requestKey: currentAvailabilityKey,
          data,
          error: '',
        })
      })
      .catch((err) => {
        if (err.name === 'AbortError') return
        setAvailabilityState({
          requestKey: currentAvailabilityKey,
          data: null,
          error:
            err.status === 404
              ? 'This booking link is invalid, inactive, or has expired.'
              : err.message || 'Unable to load advisor availability.',
        })
      })

    return () => controller.abort()
  }, [publicToken, currentAvailabilityKey, monthCursor, viewerTimezone])

  const loadingAvailability =
    Boolean(publicToken) && availabilityState.requestKey !== currentAvailabilityKey
  const availability =
    availabilityState.requestKey === currentAvailabilityKey ? availabilityState.data : null
  const availabilityError =
    availabilityState.requestKey === currentAvailabilityKey ? availabilityState.error : ''

  useEffect(() => {
    const dialog = manageConfirmationRef.current
    if (manageResult && dialog && !dialog.open) {
      dialog.showModal()
      manageConfirmationDoneRef.current?.focus()
    }
  }, [manageResult])

  const refreshAvailability = () => setAvailabilityTick((n) => n + 1)

  const handleSelectBookingSlot = (slot) => {
    setSelectedSlot(slot)
    setHoldError('')
    setHoldIdempotencyKey(slot ? generateIdempotencyKey() : '')
  }

  const handleContinueToDetails = async () => {
    if (!publicToken || !selectedSlot || acquiringHold) return
    setHoldError('')
    setAcquiringHold(true)
    const idempotencyKey = holdIdempotencyKey || generateIdempotencyKey()
    if (!holdIdempotencyKey) setHoldIdempotencyKey(idempotencyKey)

    try {
      const hold = await acquireSlotHold(publicToken, {
        start_at: selectedSlot.start_at,
        end_at: selectedSlot.end_at,
        prospect_timezone: viewerTimezone,
        idempotency_key: idempotencyKey,
      })
      setActiveHold(hold)
      setHoldExpired(false)
      setConfirmError('')
      setCurrentStep(STEPS.details)
    } catch (err) {
      if (err.status === 409) {
        setHoldError('That time slot was just reserved by someone else. Please pick another time.')
        setSelectedSlot(null)
        refreshAvailability()
      } else {
        setHoldError(err.message || 'Unable to hold this slot. Please try again.')
      }
    } finally {
      setAcquiringHold(false)
    }
  }

  const handleChangeSlot = () => {
    setActiveHold(null)
    setHoldExpired(false)
    setConfirmError('')
    setSelectedSlot(null)
    setHoldIdempotencyKey('')
    setCurrentStep(STEPS.dateTime)
    refreshAvailability()
  }

  const handleConfirmBooking = async (event) => {
    event.preventDefault()
    if (!activeHold || confirming) return
    setConfirmError('')

    if (holdExpired || Date.now() >= Date.parse(activeHold.hold_expires_at)) {
      setHoldExpired(true)
      setConfirmError('Your reservation hold has expired. Please return and select a new slot.')
      return
    }

    const fullName = `${formData.firstName.trim()} ${formData.lastName.trim()}`.trim()
    if (!fullName) {
      setConfirmError('Please enter your first and last name.')
      return
    }
    if (!isValidOptionalNorthAmericanPhone(formData.phone)) {
      setConfirmError('Please enter a valid 10-digit Canadian or US phone number.')
      return
    }

    setConfirming(true)
    try {
      const result = await confirmBooking(publicToken, activeHold.booking_id, {
        email: formData.email.trim().toLowerCase(),
        full_name: fullName,
        phone: formData.phone.trim() || null,
        company_name: formData.companyName.trim() || null,
        meeting_topic: formData.meetingTopic.trim() || null,
        prospect_notes: formData.prospectNotes.trim() || null,
      })
      setConfirmedBooking(result)
      setCancelTokenInput(result.cancel_token)
      setActiveHold(null)
      setCurrentStep(STEPS.confirmed)
      refreshAvailability()
    } catch (err) {
      if (err.status === 410) {
        setHoldExpired(true)
        setConfirmError(
          'Your reservation hold expired before confirmation. Please pick a new slot.',
        )
      } else if (err.status === 409) {
        setConfirmError('This slot is no longer available. Please pick a new time.')
      } else {
        setConfirmError(err.message || 'Unable to confirm your booking. Please try again.')
      }
    } finally {
      setConfirming(false)
    }
  }

  const handleCopyCancelToken = async (token) => {
    try {
      await navigator.clipboard.writeText(token)
      setCopyStatus('copied')
      setTimeout(() => setCopyStatus('idle'), 2000)
    } catch {
      setCopyStatus('failed')
      setTimeout(() => setCopyStatus('idle'), 2000)
    }
  }

  const resetBookingFlow = () => {
    setSelectedDate(undefined)
    setSelectedSlot(null)
    setHoldIdempotencyKey('')
    setActiveHold(null)
    setHoldExpired(false)
    setHoldError('')
    setConfirmError('')
    setConfirmedBooking(null)
    setFormData({
      firstName: '',
      lastName: '',
      email: '',
      phone: '',
      companyName: '',
      meetingTopic: '',
      prospectNotes: '',
    })
    setCurrentStep(STEPS.dateTime)
    refreshAvailability()
  }

  const handleRescheduleSubmit = async (event) => {
    event.preventDefault()
    if (manageSubmitting) return
    setManageError('')
    setManageResult(null)

    const token = cancelTokenInput.trim()
    if (token.length < 16) {
      setManageError('Please enter a valid booking management token (at least 16 characters).')
      return
    }
    if (!publicToken) {
      setManageError('A booking link token is required to reschedule.')
      return
    }
    if (!rescheduleSlot) {
      setManageError('Please select a new date and time slot.')
      return
    }

    setManageSubmitting(true)
    try {
      const updated = await reschedulePublicBooking(publicToken, {
        cancel_token: token,
        start_at: rescheduleSlot.start_at,
        end_at: rescheduleSlot.end_at,
      })
      setManageResult({
        type: 'rescheduled',
        booking: updated,
        advisorName: availability?.advisor_display_name ?? null,
        meetingType: availability?.meeting_type?.title ?? null,
        meetingMode: availability?.meeting_type ? meetingModeLabel : null,
        durationMinutes: Math.round(
          (Date.parse(updated.end_at) - Date.parse(updated.start_at)) / 60_000,
        ),
        timezone: viewerTimezone,
      })
      setRescheduleDate(undefined)
      setRescheduleSlot(null)
      refreshAvailability()
    } catch (err) {
      if (err.status === 404) {
        setManageError('Management token not found, or this booking can no longer be rescheduled.')
      } else if (err.status === 409) {
        setManageError('The new time slot was just taken. Please pick another slot.')
        refreshAvailability()
      } else {
        setManageError(err.message || 'Unable to reschedule this booking.')
      }
    } finally {
      setManageSubmitting(false)
    }
  }

  const handleCancelSubmit = async (event) => {
    event.preventDefault()
    if (manageSubmitting) return
    setManageError('')
    setManageResult(null)

    const token = cancelTokenInput.trim()
    if (token.length < 16) {
      setManageError('Please enter a valid cancellation token (at least 16 characters).')
      return
    }

    setManageSubmitting(true)
    try {
      const cancelled = await cancelPublicBooking({
        cancel_token: token,
        reason: cancelReason.trim() || null,
      })
      setManageResult({
        type: 'cancelled',
        booking: cancelled,
        advisorName: availability?.advisor_display_name ?? null,
        meetingType: availability?.meeting_type?.title ?? null,
        meetingMode: availability?.meeting_type ? meetingModeLabel : null,
        durationMinutes: Math.round(
          (Date.parse(cancelled.end_at) - Date.parse(cancelled.start_at)) / 60_000,
        ),
        timezone: viewerTimezone,
      })
      setCancelReason('')
      if (publicToken) refreshAvailability()
    } catch (err) {
      if (err.status === 404) {
        setManageError('Cancellation token not found, or this booking is already cancelled.')
      } else {
        setManageError(err.message || 'Unable to cancel this booking.')
      }
    } finally {
      setManageSubmitting(false)
    }
  }

  const handleApplyPublicToken = (event) => {
    event.preventDefault()
    const { token, error } = extractPublicToken(tokenDraft)
    if (error || !token) {
      setTokenInputError(error || 'Please enter a valid booking token.')
      return
    }
    setTokenInputError('')
    setPublicToken(token)
    setMode('book')
    setCurrentStep(STEPS.dateTime)
    navigate(`/book-meeting/${encodeURIComponent(token)}`, { replace: true })
  }

  const advisorName = availability?.advisor_display_name || 'Financial Advisor'
  const meetingType = availability?.meeting_type
  const meetingTitle = meetingType?.title || 'Consultation'
  const meetingDuration = meetingType?.duration_minutes ?? 45
  const meetingModeLabel =
    MEETING_MODE_LABELS[meetingType?.meeting_mode] || meetingType?.meeting_mode || 'Consultation'

  return (
    <div
      className={`book-meeting-page${mode === 'manage' ? ' book-meeting-manage-page' : ''}`}
    >
      <AnimatedOrbitBackground />

      <div className="booking-header">
        <div className="booking-logo-container">
          <img src={orbitLogo} alt="Orbit" className="booking-logo" />
        </div>
        <h1>{publicToken && availability ? `Book with ${advisorName}` : 'Orbit Scheduling'}</h1>
        <p>
          {meetingType?.description ||
            'Select an available slot or manage an existing appointment.'}
        </p>
      </div>

      <div
        className={`booking-card ${
          mode === 'manage'
            ? 'booking-card-manage'
            : currentStep === STEPS.details
              ? 'booking-card-details'
              : 'booking-card-date-time'
        }`}
      >
        <BookingTabs />

        <div className="login-tabs" role="tablist" aria-label="Booking action">
          <button
            type="button"
            role="tab"
            className={`login-tab ${mode === 'book' ? 'login-tab-active' : ''}`}
            aria-selected={mode === 'book'}
            onClick={() => {
              setMode('book')
              setManageError('')
              setManageResult(null)
            }}
          >
            Schedule Meeting
          </button>
          <button
            type="button"
            role="tab"
            className={`login-tab ${mode === 'manage' ? 'login-tab-active' : ''}`}
            aria-selected={mode === 'manage'}
            onClick={() => {
              setMode('manage')
              setManageTab(publicToken ? 'reschedule' : 'cancel')
              setManageError('')
              setManageResult(null)
            }}
          >
            Reschedule / Cancel
          </button>
        </div>

        {mode === 'book' && !publicToken && (
          <div className="booking-content">
            <div className="booking-section-header">
              <h2>Enter Your Advisor&apos;s Booking Link Token</h2>
              <span>INVITE LINK REQUIRED</span>
            </div>
            <p>
              To protect advisor privacy, public scheduling requires the personal booking link
              shared by your advisor.
            </p>
            <form className="booking-details-form" onSubmit={handleApplyPublicToken}>
              <div className="form-group full-width">
                <label htmlFor="public-token-input">Booking Link or Token</label>
                <input
                  id="public-token-input"
                  type="text"
                  placeholder="Paste your advisor's booking link or token"
                  value={tokenDraft}
                  onChange={(e) => {
                    setTokenDraft(e.target.value)
                    if (tokenInputError) setTokenInputError('')
                  }}
                  required
                />
              </div>
              {tokenInputError && (
                <p className="booking-error" role="alert">
                  {tokenInputError}
                </p>
              )}
              <div className="details-actions">
                <button
                  type="button"
                  className="back-button"
                  onClick={() => {
                    setMode('manage')
                    setManageTab('cancel')
                  }}
                >
                  Cancel an Existing Booking
                </button>
                <button type="submit" className="confirm-booking-button">
                  Load Availability <FiArrowRight aria-hidden="true" />
                </button>
              </div>
            </form>
          </div>
        )}

        {mode === 'book' && publicToken && (
          <>
            <BookingSteps
              currentStep={currentStep === STEPS.confirmed ? 3 : currentStep}
              titles={BOOKING_STEP_TITLES}
            />

            {currentStep === STEPS.dateTime && (
              <div className="date-time-content">
                <div className="date-time-heading">
                  <h2>Select Date &amp; Time</h2>
                  <p>
                    <span className="meeting-dot" />
                    {advisorName} · {meetingTitle} · {meetingDuration} min ({meetingModeLabel})
                  </p>
                </div>

                <MonthlySlotPicker
                  availability={availability}
                  loading={loadingAvailability}
                  error={availabilityError}
                  monthCursor={monthCursor}
                  onMonthChange={setMonthCursor}
                  selectedDate={selectedDate}
                  onSelectDate={setSelectedDate}
                  selectedSlot={selectedSlot}
                  onSelectSlot={handleSelectBookingSlot}
                  viewerTimezone={viewerTimezone}
                  timezoneOptions={timezoneOptions}
                  onChangeTimezone={setViewerTimezone}
                  onRetry={refreshAvailability}
                />

                {holdError && (
                  <p className="booking-error" role="alert">
                    <FiAlertCircle aria-hidden="true" /> {holdError}
                  </p>
                )}

                <div className="date-time-actions">
                  <button type="button" className="back-button" onClick={() => navigate('/login')}>
                    <FiArrowLeft aria-hidden="true" /> Advisor Login
                  </button>
                  <button
                    type="button"
                    className="continue-button"
                    disabled={!selectedSlot || acquiringHold || loadingAvailability}
                    onClick={() => void handleContinueToDetails()}
                  >
                    {acquiringHold ? 'Reserving slot...' : 'Continue to Details'}
                    <FiArrowRight aria-hidden="true" />
                  </button>
                </div>
              </div>
            )}

            {currentStep === STEPS.details && activeHold && (
              <div className="booking-details-content">
                <div className="booking-summary">
                  <div className="summary-item">
                    <FiClock aria-hidden="true" />
                    <div>
                      <span>CONSULTATION</span>
                      <p>
                        {meetingTitle} ({meetingDuration} min)
                      </p>
                    </div>
                  </div>
                  <div className="summary-item">
                    <FiCalendar aria-hidden="true" />
                    <div>
                      <span>RESERVED SLOT ({viewerTimezone})</span>
                      <p>{formatSlotDateTime(activeHold.start_at, viewerTimezone)}</p>
                    </div>
                  </div>
                  <div className="summary-item">
                    <FiUser aria-hidden="true" />
                    <div>
                      <span>ADVISOR</span>
                      <p>{advisorName}</p>
                    </div>
                  </div>
                  <button
                    type="button"
                    className="change-booking-button"
                    onClick={handleChangeSlot}
                  >
                    Change <FiEdit2 aria-hidden="true" />
                  </button>
                </div>

                <HoldCountdownBanner
                  key={activeHold.booking_id}
                  holdExpiresAt={activeHold.hold_expires_at}
                  onExpired={() => setHoldExpired(true)}
                />

                <form
                  className="booking-details-form"
                  onSubmit={(e) => void handleConfirmBooking(e)}
                >
                  <div className="details-heading">
                    <div>
                      <h2>Your Contact Details</h2>
                      <p>Enter your information to confirm your reserved consultation.</p>
                    </div>
                    <span>STEP 2 OF 2</span>
                  </div>

                  <div className="details-form-grid">
                    <div className="form-group">
                      <label htmlFor="booking-firstName">
                        First Name <span>*</span>
                      </label>
                      <input
                        id="booking-firstName"
                        type="text"
                        placeholder="e.g. Daniel"
                        value={formData.firstName}
                        onChange={(e) => setFormData((p) => ({ ...p, firstName: e.target.value }))}
                        maxLength={100}
                        required
                      />
                    </div>
                    <div className="form-group">
                      <label htmlFor="booking-lastName">
                        Last Name <span>*</span>
                      </label>
                      <input
                        id="booking-lastName"
                        type="text"
                        placeholder="e.g. Foster"
                        value={formData.lastName}
                        onChange={(e) => setFormData((p) => ({ ...p, lastName: e.target.value }))}
                        maxLength={100}
                        required
                      />
                    </div>
                    <div className="form-group">
                      <label htmlFor="booking-email">
                        Email Address <span>*</span>
                      </label>
                      <input
                        id="booking-email"
                        type="email"
                        placeholder="e.g. daniel.foster@domain.com"
                        value={formData.email}
                        onChange={(e) => setFormData((p) => ({ ...p, email: e.target.value }))}
                        required
                      />
                    </div>
                    <div className="form-group">
                      <label htmlFor="booking-phone">
                        Phone Number <em>(Optional)</em>
                      </label>
                      <input
                        id="booking-phone"
                        type="tel"
                        placeholder="e.g. +1 (514) 555-0167"
                        value={formData.phone}
                        onChange={(e) => setFormData((p) => ({ ...p, phone: e.target.value }))}
                        maxLength={40}
                      />
                    </div>
                    <div className="form-group">
                      <label htmlFor="booking-companyName">
                        Company <em>(Optional)</em>
                      </label>
                      <input
                        id="booking-companyName"
                        type="text"
                        placeholder="e.g. Northstar Holdings"
                        value={formData.companyName}
                        onChange={(e) =>
                          setFormData((p) => ({ ...p, companyName: e.target.value }))
                        }
                        maxLength={200}
                      />
                    </div>
                    <div className="form-group">
                      <label htmlFor="booking-meetingTopic">
                        Meeting Topic <em>(Optional)</em>
                      </label>
                      <input
                        id="booking-meetingTopic"
                        type="text"
                        placeholder="e.g. Retirement & RRSP planning"
                        value={formData.meetingTopic}
                        onChange={(e) =>
                          setFormData((p) => ({ ...p, meetingTopic: e.target.value }))
                        }
                        maxLength={250}
                      />
                    </div>
                    <div className="form-group full-width">
                      <label htmlFor="booking-notes">
                        Anything you&apos;d like the advisor to know? <em>(Optional)</em>
                      </label>
                      <textarea
                        id="booking-notes"
                        placeholder="Share goals, questions, or specific accounts you want to cover..."
                        value={formData.prospectNotes}
                        onChange={(e) =>
                          setFormData((p) => ({ ...p, prospectNotes: e.target.value }))
                        }
                        maxLength={2000}
                      />
                    </div>
                  </div>

                  <div className="security-notice">
                    <FiShield aria-hidden="true" />
                    <p>
                      Your contact details remain strictly confidential and are only shared with{' '}
                      <strong>{advisorName}</strong> to prepare for your consultation.
                    </p>
                  </div>

                  {confirmError && (
                    <p className="booking-error" role="alert">
                      {confirmError}
                    </p>
                  )}

                  <div className="details-actions">
                    <button
                      type="button"
                      className="back-button"
                      onClick={handleChangeSlot}
                      disabled={confirming}
                    >
                      <FiArrowLeft aria-hidden="true" />
                      {holdExpired ? 'Select a New Slot' : 'Back to Date & Time'}
                    </button>
                    <button
                      type="submit"
                      className="confirm-booking-button"
                      disabled={confirming || holdExpired}
                    >
                      {confirming ? 'Confirming...' : 'Confirm & Schedule Meeting'}
                      <FiArrowRight aria-hidden="true" />
                    </button>
                  </div>
                </form>
              </div>
            )}

            {currentStep === STEPS.confirmed && confirmedBooking && (
              <div className="booking-details-content" role="status">
                <div className="details-heading">
                  <div>
                    <h2>Meeting Confirmed</h2>
                    <p>
                      Your {meetingTitle} with <strong>{advisorName}</strong> is booked.
                    </p>
                  </div>
                  <FiCheck size={28} aria-hidden="true" />
                </div>

                <div className="booking-summary">
                  <div className="summary-item">
                    <FiCalendar aria-hidden="true" />
                    <div>
                      <span>DATE &amp; TIME ({confirmedBooking.prospect_timezone})</span>
                      <p>
                        {formatSlotDateTime(
                          confirmedBooking.start_at,
                          confirmedBooking.prospect_timezone,
                        )}
                      </p>
                    </div>
                  </div>
                  {confirmedBooking.meeting_topic && (
                    <div className="summary-item">
                      <FiEdit2 aria-hidden="true" />
                      <div>
                        <span>TOPIC</span>
                        <p>{confirmedBooking.meeting_topic}</p>
                      </div>
                    </div>
                  )}
                </div>

                <div className="security-notice">
                  <FiShield aria-hidden="true" />
                  <div>
                    <p>
                      <strong>Save your management token</strong> — you will need it if you ever
                      want to reschedule or cancel this appointment:
                    </p>
                    <p style={{ wordBreak: 'break-all', fontFamily: 'monospace', marginTop: 6 }}>
                      {confirmedBooking.cancel_token}
                    </p>
                    <button
                      type="button"
                      className="back-button"
                      style={{ marginTop: 8 }}
                      onClick={() => void handleCopyCancelToken(confirmedBooking.cancel_token)}
                    >
                      <FiCopy aria-hidden="true" />{' '}
                      {copyStatus === 'copied'
                        ? 'Copied!'
                        : copyStatus === 'failed'
                          ? "Couldn't copy"
                          : 'Copy management token'}
                    </button>
                  </div>
                </div>

                <div className="details-actions">
                  <button
                    type="button"
                    className="back-button"
                    onClick={() => {
                      setMode('manage')
                      setManageTab('reschedule')
                      setManageError('')
                      setManageResult(null)
                    }}
                  >
                    Reschedule or Cancel
                  </button>
                  <button
                    type="button"
                    className="confirm-booking-button"
                    onClick={resetBookingFlow}
                  >
                    Book Another Meeting
                  </button>
                </div>
              </div>
            )}
          </>
        )}

        {mode === 'manage' && (
          <div className="booking-details-content manage-booking-content">
            <header className="manage-booking-header">
              <div className="manage-booking-heading">
                <span className="manage-booking-heading-icon" aria-hidden="true">
                  <FiCalendar />
                </span>
                <div>
                  <p className="manage-booking-eyebrow">Appointment settings</p>
                  <h2>Manage your appointment</h2>
                  <p>Update your meeting time or cancel your scheduled session.</p>
                </div>
              </div>
              {meetingType && (
                <aside className="manage-session-summary" aria-label="Session details">
                  <span>Session type</span>
                  <strong>{meetingTitle}</strong>
                  <small>
                    <FiClock aria-hidden="true" />
                    {meetingDuration} min <span aria-hidden="true">·</span> {meetingModeLabel}
                  </small>
                </aside>
              )}
            </header>

            <fieldset
              className={`manage-action-switch${publicToken ? '' : ' manage-action-switch-single'}`}
            >
              <legend className="visually-hidden">Appointment action</legend>
              {publicToken && (
                <button
                  type="button"
                  className={`manage-action-button${manageTab === 'reschedule' ? ' manage-action-button-selected' : ''}`}
                  aria-pressed={manageTab === 'reschedule'}
                  onClick={() => {
                    setManageTab('reschedule')
                    setManageError('')
                    setManageResult(null)
                  }}
                >
                  <span className="manage-action-icon" aria-hidden="true">
                    <FiRefreshCw />
                  </span>
                  <span className="manage-action-copy">
                    <strong>Reschedule</strong>
                    <small>Choose a new date and time</small>
                  </span>
                </button>
              )}
              <button
                type="button"
                className={`manage-action-button manage-action-button-cancel${manageTab === 'cancel' ? ' manage-action-button-cancel-selected' : ''}`}
                aria-pressed={manageTab === 'cancel'}
                onClick={() => {
                  setManageTab('cancel')
                  setManageError('')
                  setManageResult(null)
                }}
              >
                <span className="manage-action-icon" aria-hidden="true">
                  <FiXCircle />
                </span>
                <span className="manage-action-copy">
                  <strong>Cancel booking</strong>
                  <small>Cancel this scheduled session</small>
                </span>
              </button>
            </fieldset>

            {manageTab === 'reschedule' && publicToken && (
              <form
                className="booking-details-form manage-booking-form"
                onSubmit={(e) => void handleRescheduleSubmit(e)}
              >
                <div className="manage-token-panel">
                  <div className="manage-token-copy">
                    <span className="manage-token-icon" aria-hidden="true">
                      <FiShield />
                    </span>
                    <div>
                      <label htmlFor="reschedule-token">
                        Booking management token <span>*</span>
                      </label>
                      <p id="reschedule-token-help">
                        Find this secure token in your booking confirmation.
                      </p>
                    </div>
                  </div>
                  <input
                    id="reschedule-token"
                    type="text"
                    minLength={16}
                    maxLength={256}
                    placeholder="Paste your management token"
                    value={cancelTokenInput}
                    onChange={(e) => setCancelTokenInput(e.target.value)}
                    aria-describedby="reschedule-token-help"
                    required
                  />
                </div>

                <section className="manage-time-section" aria-labelledby="manage-time-title">
                  <div className="manage-section-heading">
                    <div>
                      <h3 id="manage-time-title">Choose a new time</h3>
                      <p>Select an available date and time for your appointment.</p>
                    </div>
                    <span>New appointment time</span>
                  </div>
                  <MonthlySlotPicker
                    availability={availability}
                    loading={loadingAvailability}
                    error={availabilityError}
                    monthCursor={monthCursor}
                    onMonthChange={setMonthCursor}
                    selectedDate={rescheduleDate}
                    onSelectDate={setRescheduleDate}
                    selectedSlot={rescheduleSlot}
                    onSelectSlot={setRescheduleSlot}
                    viewerTimezone={viewerTimezone}
                    timezoneOptions={timezoneOptions}
                    onChangeTimezone={setViewerTimezone}
                    onRetry={refreshAvailability}
                  />
                </section>

                {manageError && (
                  <p className="booking-error" role="alert">
                    {manageError}
                  </p>
                )}

                <div className="details-actions manage-form-actions">
                  <button type="button" className="back-button" onClick={() => setMode('book')}>
                    <FiArrowLeft aria-hidden="true" /> Back to booking
                  </button>
                  <button
                    type="submit"
                    className="confirm-booking-button manage-primary-button"
                    disabled={manageSubmitting || !rescheduleSlot}
                  >
                    {manageSubmitting ? 'Rescheduling...' : 'Confirm new time'}
                    <FiArrowRight aria-hidden="true" />
                  </button>
                </div>
              </form>
            )}

            {manageTab === 'cancel' && (
              <form
                className="booking-details-form manage-booking-form"
                onSubmit={(e) => void handleCancelSubmit(e)}
              >
                <div className="manage-token-panel">
                  <div className="manage-token-copy">
                    <span className="manage-token-icon" aria-hidden="true">
                      <FiShield />
                    </span>
                    <div>
                      <label htmlFor="cancel-token">
                        Cancellation token <span>*</span>
                      </label>
                      <p id="cancel-token-help">
                        Find this secure token in your booking confirmation.
                      </p>
                    </div>
                  </div>
                  <input
                    id="cancel-token"
                    type="text"
                    minLength={16}
                    maxLength={256}
                    placeholder="Paste your cancellation token"
                    value={cancelTokenInput}
                    onChange={(e) => setCancelTokenInput(e.target.value)}
                    aria-describedby="cancel-token-help"
                    required
                  />
                </div>

                <section className="manage-cancel-panel" aria-labelledby="manage-cancel-title">
                  <div className="manage-cancel-heading">
                    <span className="manage-cancel-icon" aria-hidden="true">
                      <FiXCircle />
                    </span>
                    <div>
                      <h3 id="manage-cancel-title">Cancel your appointment</h3>
                      <p>You may optionally share a reason for cancelling.</p>
                    </div>
                  </div>
                  <div className="form-group full-width">
                    <label htmlFor="cancel-reason">
                      Reason for cancellation <em>(Optional)</em>
                    </label>
                    <textarea
                      id="cancel-reason"
                      maxLength={500}
                      placeholder="Let your advisor know why you need to cancel..."
                      value={cancelReason}
                      onChange={(e) => setCancelReason(e.target.value)}
                    />
                  </div>
                </section>

                {manageError && (
                  <p className="booking-error" role="alert">
                    {manageError}
                  </p>
                )}

                <div className="details-actions manage-form-actions">
                  <button type="button" className="back-button" onClick={() => setMode('book')}>
                    <FiArrowLeft aria-hidden="true" /> Back to booking
                  </button>
                  <button
                    type="submit"
                    className="confirm-booking-button manage-danger-button"
                    disabled={manageSubmitting}
                  >
                    {manageSubmitting ? 'Cancelling...' : 'Cancel appointment'}
                    <FiXCircle aria-hidden="true" />
                  </button>
                </div>
              </form>
            )}

            {manageResult && (
              <dialog
                ref={manageConfirmationRef}
                className="appointment-confirmation"
                aria-labelledby="manage-confirmation-title"
                aria-describedby="appointment-confirmation-description"
                onClose={() => setManageResult(null)}
              >
                <div className="appointment-confirmation-content">
                  <div
                    className={`appointment-confirmation-icon${manageResult.type === 'cancelled' ? ' appointment-confirmation-icon-cancelled' : ''}`}
                    aria-hidden="true"
                  >
                    {manageResult.type === 'cancelled' ? <FiXCircle /> : <FiCheck />}
                  </div>
                  <p
                    className={`appointment-confirmation-eyebrow${manageResult.type === 'cancelled' ? ' appointment-confirmation-eyebrow-cancelled' : ''}`}
                  >
                    {manageResult.type === 'cancelled'
                      ? 'Appointment cancelled'
                      : 'Appointment updated'}
                  </p>
                  <h2 id="manage-confirmation-title">
                    {manageResult.type === 'cancelled'
                      ? 'Your meeting has been cancelled'
                      : 'Your meeting has been rescheduled'}
                  </h2>
                  <p id="appointment-confirmation-description">
                    {manageResult.type === 'cancelled'
                      ? manageResult.meetingType && manageResult.advisorName
                        ? `Your ${manageResult.meetingType} appointment with ${manageResult.advisorName} has been cancelled.`
                        : 'Your appointment has been cancelled.'
                      : `Your new ${manageResult.meetingType || 'appointment'} with ${manageResult.advisorName || 'your advisor'} is confirmed.`}
                  </p>

                  <dl className="appointment-confirmation-details">
                    <div>
                      <dt>Session type</dt>
                      <dd>{manageResult.meetingType || 'See your booking confirmation'}</dd>
                    </div>
                    <div>
                      <dt>
                        {manageResult.type === 'cancelled'
                          ? 'Cancelled appointment'
                          : 'New date and time'}
                      </dt>
                      <dd>
                        {formatSlotDateTime(
                          manageResult.booking.start_at,
                          manageResult.timezone,
                        )}
                      </dd>
                    </div>
                    <div>
                      <dt>Duration</dt>
                      <dd>{manageResult.durationMinutes} minutes</dd>
                    </div>
                    <div>
                      <dt>Meeting format</dt>
                      <dd>{manageResult.meetingMode || 'Not available'}</dd>
                    </div>
                    <div>
                      <dt>Time zone</dt>
                      <dd>{manageResult.timezone}</dd>
                    </div>
                  </dl>

                  <button
                    ref={manageConfirmationDoneRef}
                    type="button"
                    className="appointment-confirmation-done"
                    onClick={() => manageConfirmationRef.current?.close()}
                  >
                    Done
                  </button>
                </div>
              </dialog>
            )}

          </div>
        )}
      </div>
    </div>
  )
}

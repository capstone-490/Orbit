// Substantial AI assistance used; verified with frontend tests and production build.

import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import DateTimeStep from '../components/booking/DateTimeStep'
import {
  BOOKING_TIME_ZONE,
  getManagedBooking,
  rescheduleManagedBooking,
  toBookingStart,
} from '../services/BookingApi'
import '../styles/BookMeeting.css'

function dateInBookingZone(value) {
  const parts = new Intl.DateTimeFormat('en-US', {
    timeZone: BOOKING_TIME_ZONE,
    year: 'numeric',
    month: 'numeric',
    day: 'numeric',
  }).formatToParts(new Date(value))
  const part = (type) => Number(parts.find((item) => item.type === type).value)
  return new Date(part('year'), part('month') - 1, part('day'))
}

function formatBookingDateTime(value) {
  return new Intl.DateTimeFormat('en-US', {
    timeZone: BOOKING_TIME_ZONE,
    dateStyle: 'full',
    timeStyle: 'short',
  }).format(new Date(value))
}

function ManageBooking() {
  const { token } = useParams()
  const navigate = useNavigate()
  const [booking, setBooking] = useState(null)
  const [selectedDate, setSelectedDate] = useState(undefined)
  const [selectedTime, setSelectedTime] = useState(null)
  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState(null)
  const [success, setSuccess] = useState(null)

  useEffect(() => {
    let active = true
    getManagedBooking(token)
      .then((result) => {
        if (active) {
          setBooking(result)
          setSelectedDate(dateInBookingZone(result.meeting_date))
        }
      })
      .catch((requestError) => active && setError(requestError.message))
      .finally(() => active && setLoading(false))
    return () => {
      active = false
    }
  }, [token])

  const submitReschedule = async () => {
    if (!selectedDate || !selectedTime || submitting) return
    setSubmitting(true)
    setError(null)
    setSuccess(null)
    try {
      const newStart = toBookingStart(selectedDate, selectedTime)
      let result = await rescheduleManagedBooking(token, newStart)
      if (!result.meeting_uri) {
        const refreshedBooking = await getManagedBooking(token)
        result = { ...result, meeting_uri: refreshedBooking.meeting_uri }
      }
      setBooking((current) => ({
        ...current,
        meeting_date: result.meeting_date,
        meeting_uri: result.meeting_uri ?? current.meeting_uri,
      }))
      setSuccess(result)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setSubmitting(false)
    }
  }

  if (loading)
    return (
      <main className="book-meeting-page">
        <p>Loading booking...</p>
      </main>
    )

  return (
    <main className="book-meeting-page">
      <div className="booking-header">
        <h1>Manage your meeting</h1>
        {booking && <p>With {booking.advisor_name}</p>}
      </div>
      <section className="booking-card booking-card-date-time">
        {!booking ? (
          <p className="booking-error" role="alert">
            {error}
          </p>
        ) : (
          <>
            <p className="manage-booking-current">
              Current time: <strong>{formatBookingDateTime(booking.meeting_date)}</strong>
            </p>
            {!success && booking.meeting_uri && (
              <p className="manage-booking-current">
                <a href={booking.meeting_uri} target="_blank" rel="noreferrer">
                  {booking.meeting_uri}
                </a>
              </p>
            )}
            {success && (
              <div className="manage-booking-success" role="status">
                <h2>Meeting rescheduled</h2>
                <p>
                  Your meeting is now scheduled for{' '}
                  {formatBookingDateTime(success.meeting_date)}.
                </p>
                {success.meeting_uri ? (
                  <a href={success.meeting_uri} target="_blank" rel="noreferrer">
                    {success.meeting_uri}
                  </a>
                ) : (
                  <p>This meeting does not have a Google Meet link.</p>
                )}
                <button
                  type="button"
                  className="continue-button"
                  onClick={() => navigate('/book-meeting')}
                >
                  Done
                </button>
              </div>
            )}
            {error && (
              <p className="booking-error" role="alert">
                {error}
              </p>
            )}
            {!success && (
              <DateTimeStep
                selectedDate={selectedDate}
                setSelectedDate={setSelectedDate}
                selectedTime={selectedTime}
                setSelectedTime={setSelectedTime}
                meetingName="Meeting"
                duration={booking.duration_minutes}
                manageToken={token}
                manageMode
                hideBack
                continueLabel={submitting ? 'Updating...' : 'Confirm New Time'}
                continueDisabled={submitting}
                onContinue={submitReschedule}
              />
            )}
          </>
        )}
      </section>
    </main>
  )
}

export default ManageBooking

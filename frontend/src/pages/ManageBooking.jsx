// Substantial AI assistance used; verified with frontend tests and production build.

import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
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
      const result = await rescheduleManagedBooking(token, newStart)
      setBooking((current) => ({ ...current, meeting_date: result.meeting_date }))
      setSuccess(`Your meeting is now scheduled for ${formatBookingDateTime(result.meeting_date)}.`)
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
            {success && <p role="status">{success}</p>}
            {error && (
              <p className="booking-error" role="alert">
                {error}
              </p>
            )}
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
          </>
        )}
      </section>
    </main>
  )
}

export default ManageBooking

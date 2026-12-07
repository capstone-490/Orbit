const API_BASE_URL = import.meta.env.VITE_API_URL

async function readError(response) {
  try {
    const data = await response.json()

    if (typeof data.detail === 'string') {
      return data.detail
    }
  } catch {
    // Fall back to the standard error message.
  }

  return 'Unable to reschedule the meeting. Please try again.'
}

function requirePositiveId(value, fieldName) {
  if (!Number.isSafeInteger(value) || value <= 0) {
    throw new Error(`${fieldName} must be a positive integer.`)
  }
}

export async function getAdvisorMeetings(advisorId) {
  requirePositiveId(advisorId, 'advisorId')

  const response = await fetch(`${API_BASE_URL}/meetings/${advisorId}`, {
    credentials: 'include',
  })

  if (!response.ok) {
    throw new Error('Unable to load meetings.')
  }

  return response.json()
}

// Every meeting this advisor has had or has booked with one client
export async function getClientMeetings(advisorId, clientId) {
  requirePositiveId(advisorId, 'advisorId')
  requirePositiveId(clientId, 'clientId')

  const response = await fetch(`${API_BASE_URL}/meetings/${advisorId}/${clientId}`, {
    credentials: 'include',
  })

  if (!response.ok) {
    throw new Error('Unable to load meetings.')
  }

  return response.json()
}

// The client's next scheduled meeting and the meetings that have already
// started, newest first. Cancelled meetings in the future are left out.
export function splitClientMeetings(meetings, now = new Date()) {
  const startOf = (meeting) => new Date(meeting.meeting_date).getTime()
  const current = now.getTime()

  const upcoming = meetings
    .filter((meeting) => meeting.completion_status === 'Scheduled' && startOf(meeting) >= current)
    .sort((a, b) => startOf(a) - startOf(b))
  const previous = meetings
    .filter((meeting) => startOf(meeting) < current)
    .sort((a, b) => startOf(b) - startOf(a))

  return { next: upcoming[0] ?? null, previous }
}

export async function rescheduleMeeting(meetingId, newStart) {
  requirePositiveId(meetingId, 'meetingId')

  if (typeof newStart !== 'string' || !newStart.trim() || Number.isNaN(Date.parse(newStart))) {
    throw new Error('newStart must be a valid date.')
  }

  const response = await fetch(`${API_BASE_URL}/meetings/${meetingId}/reschedule`, {
    method: 'PATCH',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      new_start: newStart,
    }),
  })

  if (!response.ok) {
    const message = await readError(response)
    const error = new Error(message)
    error.status = response.status
    throw error
  }

  return response.json()
}

export async function getMeetingBriefingNotes(meetingId) {
  requirePositiveId(meetingId, 'meetingId')

  const response = await fetch(`${API_BASE_URL}/meetings/${meetingId}/briefing-notes`, {
    credentials: 'include',
  })

  if (!response.ok) {
    let message = 'Unable to load briefing notes. Please try again.'

    try {
      const data = await response.json()
      if (typeof data.detail === 'string') {
        message = data.detail
      }
    } catch {
      // Keep the fallback message.
    }

    const error = new Error(message)
    error.status = response.status
    throw error
  }

  return response.json()
}

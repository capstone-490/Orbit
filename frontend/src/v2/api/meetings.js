import { API_V2_BASE, v2Request } from './client'

export const listMeetings = ({
  client_id,
  completion_status,
  limit = 100,
  offset = 0,
  signal,
} = {}) =>
  v2Request('/meetings', { query: { client_id, completion_status, limit, offset }, signal })

export const createMeeting = (payload) => v2Request('/meetings', { method: 'POST', body: payload })

export const getMeetingBriefingNotes = (meetingId, { signal } = {}) =>
  v2Request(`/meetings/${meetingId}/briefing-notes`, { signal })

export const rescheduleMeeting = (meetingId, { start_at, end_at }) =>
  v2Request(`/meetings/${meetingId}/reschedule`, {
    method: 'PATCH',
    body: { start_at, end_at },
  })

export const updateMeetingStatus = (meetingId, completion_status) =>
  v2Request(`/meetings/${meetingId}/status`, {
    method: 'PATCH',
    body: { completion_status },
  })

export const getGoogleConnectionStatus = ({ signal } = {}) =>
  v2Request('/integrations/google/status', { signal })

export const disconnectGoogle = () => v2Request('/integrations/google', { method: 'DELETE' })

export const GOOGLE_AUTHORIZE_URL = `${API_V2_BASE}/integrations/google/authorize`

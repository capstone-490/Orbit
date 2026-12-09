import { API_BASE_URL, apiRequest } from './client'

export const listMeetings = ({
  client_id,
  completion_status,
  start_after,
  end_before,
  limit = 100,
  offset = 0,
  signal,
} = {}) =>
  apiRequest('/meetings', {
    query: { client_id, completion_status, start_after, end_before, limit, offset },
    signal,
  })

export const getMeeting = (meetingId, { signal } = {}) =>
  apiRequest(`/meetings/${meetingId}`, { signal })

export const createMeeting = (payload) => apiRequest('/meetings', { method: 'POST', body: payload })

export const getMeetingBriefingNotes = (meetingId, { signal } = {}) =>
  apiRequest(`/meetings/${meetingId}/briefing-notes`, { signal })

export const rescheduleMeeting = (meetingId, { start_at, end_at }) =>
  apiRequest(`/meetings/${meetingId}/reschedule`, {
    method: 'PATCH',
    body: { start_at, end_at },
  })

export const updateMeetingStatus = (meetingId, completion_status) =>
  apiRequest(`/meetings/${meetingId}/status`, {
    method: 'PATCH',
    body: { completion_status },
  })

export const deleteMeeting = (meetingId) =>
  apiRequest(`/meetings/${meetingId}`, { method: 'DELETE' })

export const getGoogleConnectionStatus = ({ signal } = {}) =>
  apiRequest('/integrations/google/status', { signal })

export const createGoogleMeetSpace = () =>
  apiRequest('/integrations/google/spaces', { method: 'POST' })

export const disconnectGoogle = () => apiRequest('/integrations/google', { method: 'DELETE' })

export const GOOGLE_AUTHORIZE_URL = `${API_BASE_URL}/integrations/google/authorize`

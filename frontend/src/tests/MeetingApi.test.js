import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { API_BASE_URL } from '../api/client'
import {
  createMeeting,
  deleteMeeting,
  disconnectGoogle,
  GOOGLE_AUTHORIZE_URL,
  getGoogleConnectionStatus,
  getMeetingBriefingNotes,
  listMeetings,
  rescheduleMeeting,
  updateMeetingStatus,
} from '../api/meetings'

function jsonResponse(body, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: vi.fn().mockResolvedValue(body),
  }
}

const MEETING_ID = '0195a1b2-c3d4-7e5f-8a9b-444444444444'
const CLIENT_ID = '0195a1b2-c3d4-7e5f-8a9b-0c1d2e3f4a5b'

describe('Meetings & Google Integration API (v2)', () => {
  let fetchMock

  beforeEach(() => {
    fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('lists meetings with optional filter params', async () => {
    fetchMock.mockResolvedValue(jsonResponse([]))

    await listMeetings({ client_id: CLIENT_ID, completion_status: 'scheduled', limit: 20 })

    expect(fetchMock).toHaveBeenCalledWith(
      `${API_BASE_URL}/meetings?client_id=${CLIENT_ID}&completion_status=scheduled&limit=20&offset=0`,
      expect.objectContaining({ method: 'GET', credentials: 'include' }),
    )
  })

  it('creates, reschedules, updates status, fetches briefing notes, and deletes a meeting', async () => {
    const createPayload = {
      title: 'Portfolio Review',
      start_at: '2026-12-10T15:00:00.000Z',
      end_at: '2026-12-10T15:45:00.000Z',
      client_id: CLIENT_ID,
      meeting_mode: 'video',
    }
    fetchMock.mockResolvedValue(jsonResponse({ id: MEETING_ID, ...createPayload }, 201))
    await createMeeting(createPayload)
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/meetings`,
      expect.objectContaining({ method: 'POST', body: JSON.stringify(createPayload) }),
    )

    fetchMock.mockResolvedValue(jsonResponse([{ id: 'n1', title: 'Prep', content: 'Notes' }]))
    await getMeetingBriefingNotes(MEETING_ID)
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/meetings/${MEETING_ID}/briefing-notes`,
      expect.objectContaining({ method: 'GET' }),
    )

    const windowPayload = {
      start_at: '2026-12-12T15:00:00.000Z',
      end_at: '2026-12-12T15:45:00.000Z',
    }
    fetchMock.mockResolvedValue(jsonResponse({ id: MEETING_ID }))
    await rescheduleMeeting(MEETING_ID, windowPayload)
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/meetings/${MEETING_ID}/reschedule`,
      expect.objectContaining({ method: 'PATCH', body: JSON.stringify(windowPayload) }),
    )

    await updateMeetingStatus(MEETING_ID, 'completed')
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/meetings/${MEETING_ID}/status`,
      expect.objectContaining({
        method: 'PATCH',
        body: JSON.stringify({ completion_status: 'completed' }),
      }),
    )

    fetchMock.mockResolvedValue({ ok: true, status: 204, json: vi.fn() })
    await expect(deleteMeeting(MEETING_ID)).resolves.toBeNull()
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/meetings/${MEETING_ID}`,
      expect.objectContaining({ method: 'DELETE' }),
    )
  })

  it('exposes Google integration status, authorize URL, and disconnect', async () => {
    expect(GOOGLE_AUTHORIZE_URL).toBe(`${API_BASE_URL}/integrations/google/authorize`)

    fetchMock.mockResolvedValue(
      jsonResponse({ connected: true, status: 'active', has_calendar: true }),
    )
    await expect(getGoogleConnectionStatus()).resolves.toMatchObject({ connected: true })
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/integrations/google/status`,
      expect.objectContaining({ method: 'GET', credentials: 'include' }),
    )

    fetchMock.mockResolvedValue({ ok: true, status: 204, json: vi.fn() })
    await expect(disconnectGoogle()).resolves.toBeNull()
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/integrations/google`,
      expect.objectContaining({ method: 'DELETE' }),
    )
  })
})

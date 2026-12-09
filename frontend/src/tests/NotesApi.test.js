// Substantial AI assistance used.
// AI was used to assist with API unit testing, fetch mocking,
// HTTP request validation, response assertions, and error scenarios.
// The test cases were reviewed and adapted by me.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { API_BASE_URL } from '../api/client'
import {
  createClientNote,
  deleteNote,
  getNote,
  listClientNotes,
  listNoteHistory,
  updateNote,
} from '../api/notes'

function jsonResponse(body, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: vi.fn().mockResolvedValue(body),
  }
}

const CLIENT_ID = '0195a1b2-c3d4-7e5f-8a9b-0c1d2e3f4a5b'
const NOTE_ID = '0195a1b2-c3d4-7e5f-8a9b-222222222222'

describe('Notes API (v2)', () => {
  let fetchMock

  beforeEach(() => {
    fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('lists client notes with pagination params', async () => {
    const notes = [{ id: NOTE_ID, title: 'Kickoff', content: 'Notes' }]
    fetchMock.mockResolvedValue(jsonResponse(notes))

    await expect(listClientNotes(CLIENT_ID, { limit: 25, offset: 5 })).resolves.toEqual(notes)
    expect(fetchMock).toHaveBeenCalledWith(
      `${API_BASE_URL}/clients/${CLIENT_ID}/notes?limit=25&offset=5`,
      expect.objectContaining({ method: 'GET', credentials: 'include' }),
    )
  })

  it('creates a client note', async () => {
    const created = { id: NOTE_ID, title: 'Prep', content: 'Review RRSP' }
    fetchMock.mockResolvedValue(jsonResponse(created, 201))

    await expect(
      createClientNote(CLIENT_ID, { title: 'Prep', content: 'Review RRSP' }),
    ).resolves.toEqual(created)
    expect(fetchMock).toHaveBeenCalledWith(
      `${API_BASE_URL}/clients/${CLIENT_ID}/notes`,
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({ title: 'Prep', content: 'Review RRSP' }),
      }),
    )
  })

  it('fetches, updates, lists history for, and deletes a note by noteId', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ id: NOTE_ID }))
    await getNote(NOTE_ID)
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/notes/${NOTE_ID}`,
      expect.objectContaining({ method: 'GET' }),
    )

    await updateNote(NOTE_ID, { title: 'Updated', content: 'New text' })
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/notes/${NOTE_ID}`,
      expect.objectContaining({
        method: 'PATCH',
        body: JSON.stringify({ title: 'Updated', content: 'New text' }),
      }),
    )

    const history = [{ id: 'hist-1', version_number: 1, title: 'Prep', content: 'Old text' }]
    fetchMock.mockResolvedValue(jsonResponse(history))
    await expect(listNoteHistory(NOTE_ID)).resolves.toEqual(history)
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/notes/${NOTE_ID}/history`,
      expect.objectContaining({ method: 'GET' }),
    )

    fetchMock.mockResolvedValue({ ok: true, status: 204, json: vi.fn() })
    await expect(deleteNote(NOTE_ID)).resolves.toBeNull()
    expect(fetchMock).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/notes/${NOTE_ID}`,
      expect.objectContaining({ method: 'DELETE' }),
    )
  })
})

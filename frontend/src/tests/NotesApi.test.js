// Substantial AI assistance used.
// AI was used to assist with API unit testing, fetch mocking,
// HTTP request validation, response assertions, and error scenarios.
// The test cases were reviewed and adapted by me.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { API_BASE_URL } from '../services/AuthApi'
import {
  createClientNote,
  deleteClientNote,
  getClientNoteHistory,
  getClientNotes,
  updateClientNote,
} from '../services/NotesApi'

const notePayload = {
  title: 'Investment discussion',
  content: 'Discussed investment goals.',
}

const savedNote = {
  id: 1,
  ...notePayload,
  client_id: 1,
  author_id: 1,
  author_type: 'Advisor',
  created_at: '2026-11-27T12:00:00Z',
  updated_at: '2026-11-27T12:00:00Z',
}

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn())
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('NotesApi', () => {
  describe('getClientNotes', () => {
    it('retrieves client notes with credentials', async () => {
      fetch.mockResolvedValue({
        ok: true,
        json: async () => [savedNote],
      })

      await expect(getClientNotes(1)).resolves.toEqual([savedNote])

      expect(fetch).toHaveBeenCalledWith(`${API_BASE_URL}/clients/1/notes`, {
        credentials: 'include',
      })
    })

    it('returns an empty array when no notes exist', async () => {
      fetch.mockResolvedValue({
        ok: true,
        json: async () => [],
      })

      await expect(getClientNotes(1)).resolves.toEqual([])
    })

    it.each([401, 403, 404, 500])(
      'throws when loading notes fails with status %s',
      async (status) => {
        fetch.mockResolvedValue({
          ok: false,
          status,
        })

        await expect(getClientNotes(1)).rejects.toThrow('Unable to load client notes.')
      },
    )

    it('propagates network failures', async () => {
      fetch.mockRejectedValue(new TypeError('Network unavailable'))

      await expect(getClientNotes(1)).rejects.toThrow('Network unavailable')
    })
  })

  describe('createClientNote', () => {
    it('sends a POST request with the note payload', async () => {
      fetch.mockResolvedValue({
        ok: true,
        status: 201,
        json: async () => savedNote,
      })

      await expect(createClientNote(1, notePayload)).resolves.toEqual(savedNote)

      expect(fetch).toHaveBeenCalledWith(`${API_BASE_URL}/clients/1/notes`, {
        method: 'POST',
        credentials: 'include',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(notePayload),
      })
    })

    it.each([401, 403, 404, 422, 500])(
      'throws when creating a note fails with status %s',
      async (status) => {
        fetch.mockResolvedValue({
          ok: false,
          status,
        })

        await expect(createClientNote(1, notePayload)).rejects.toThrow(
          'Unable to create client note.',
        )
      },
    )

    it('propagates network failures', async () => {
      fetch.mockRejectedValue(new TypeError('Network unavailable'))

      await expect(createClientNote(1, notePayload)).rejects.toThrow('Network unavailable')
    })
  })
})

const updatedPayload = {
  title: 'Updated investment discussion',
  content: 'Discussed retirement planning and investment goals.',
}

const updatedNote = {
  ...savedNote,
  ...updatedPayload,
  updated_at: '2026-11-28T14:00:00Z',
}

const historicalVersion = {
  id: 1,
  note_id: 1,
  title: savedNote.title,
  content: savedNote.content,
  version_number: 1,
  edited_by: 1,
  version_updated_at: savedNote.updated_at,
  archived_at: updatedNote.updated_at,
}

describe('updateClientNote', () => {
  it('sends a PATCH request with the updated note payload', async () => {
    fetch.mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => updatedNote,
    })

    await expect(updateClientNote(1, 1, updatedPayload)).resolves.toEqual(updatedNote)

    expect(fetch).toHaveBeenCalledWith(`${API_BASE_URL}/clients/1/notes/1`, {
      method: 'PATCH',
      credentials: 'include',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(updatedPayload),
    })
  })

  it.each([401, 403, 404, 422, 500])(
    'throws when updating a note fails with status %s',
    async (status) => {
      fetch.mockResolvedValue({
        ok: false,
        status,
      })

      await expect(updateClientNote(1, 1, updatedPayload)).rejects.toThrow(
        'Unable to update client note.',
      )
    },
  )

  it('propagates network failures', async () => {
    fetch.mockRejectedValue(new TypeError('Network unavailable'))

    await expect(updateClientNote(1, 1, updatedPayload)).rejects.toThrow('Network unavailable')
  })
})

describe('getClientNoteHistory', () => {
  it('retrieves previous note versions with credentials', async () => {
    fetch.mockResolvedValue({
      ok: true,
      json: async () => [historicalVersion],
    })

    await expect(getClientNoteHistory(1, 1)).resolves.toEqual([historicalVersion])

    expect(fetch).toHaveBeenCalledWith(`${API_BASE_URL}/clients/1/notes/1/history`, {
      credentials: 'include',
    })
  })

  it('returns an empty array when no previous versions exist', async () => {
    fetch.mockResolvedValue({
      ok: true,
      json: async () => [],
    })

    await expect(getClientNoteHistory(1, 1)).resolves.toEqual([])
  })

  it('preserves the returned version order', async () => {
    const secondVersion = {
      ...historicalVersion,
      id: 2,
      version_number: 2,
    }

    const versions = [secondVersion, historicalVersion]

    fetch.mockResolvedValue({
      ok: true,
      json: async () => versions,
    })

    await expect(getClientNoteHistory(1, 1)).resolves.toEqual(versions)
  })

  it.each([401, 403, 404, 500])(
    'throws when loading history fails with status %s',
    async (status) => {
      fetch.mockResolvedValue({
        ok: false,
        status,
      })

      await expect(getClientNoteHistory(1, 1)).rejects.toThrow('Unable to load note history.')
    },
  )

  it('propagates network failures', async () => {
    fetch.mockRejectedValue(new TypeError('Network unavailable'))

    await expect(getClientNoteHistory(1, 1)).rejects.toThrow('Network unavailable')
  })
})

describe('deleteClientNote', () => {
  it('sends a DELETE request with credentials', async () => {
    fetch.mockResolvedValue({
      ok: true,
      status: 204,
    })

    await expect(deleteClientNote(1, 1)).resolves.toBeUndefined()

    expect(fetch).toHaveBeenCalledWith(`${API_BASE_URL}/clients/1/notes/1`, {
      method: 'DELETE',
      credentials: 'include',
    })
  })

  it.each([401, 403, 404, 500])(
    'throws when deleting a note fails with status %s',
    async (status) => {
      fetch.mockResolvedValue({
        ok: false,
        status,
      })

      await expect(deleteClientNote(1, 1)).rejects.toThrow('Unable to delete client note.')
    },
  )

  it('propagates network failures', async () => {
    fetch.mockRejectedValue(new TypeError('Network unavailable'))

    await expect(deleteClientNote(1, 1)).rejects.toThrow('Network unavailable')
  })
})

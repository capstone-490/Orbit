import { v2Request } from './client'

export const listClientNotes = (clientId, { limit = 50, offset = 0, signal } = {}) =>
  v2Request(`/clients/${clientId}/notes`, { query: { limit, offset }, signal })

export const createClientNote = (clientId, { title, content }) =>
  v2Request(`/clients/${clientId}/notes`, { method: 'POST', body: { title, content } })

export const updateNote = (noteId, payload) =>
  v2Request(`/notes/${noteId}`, { method: 'PATCH', body: payload })

export const deleteNote = (noteId) => v2Request(`/notes/${noteId}`, { method: 'DELETE' })

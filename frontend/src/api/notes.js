import { apiRequest } from './client'

export const listClientNotes = (clientId, { limit = 50, offset = 0, signal } = {}) =>
  apiRequest(`/clients/${clientId}/notes`, { query: { limit, offset }, signal })

export const createClientNote = (clientId, { title, content }) =>
  apiRequest(`/clients/${clientId}/notes`, { method: 'POST', body: { title, content } })

export const getNote = (noteId, { signal } = {}) => apiRequest(`/notes/${noteId}`, { signal })

export const updateNote = (noteId, payload) =>
  apiRequest(`/notes/${noteId}`, { method: 'PATCH', body: payload })

export const deleteNote = (noteId) => apiRequest(`/notes/${noteId}`, { method: 'DELETE' })

export const listNoteHistory = (noteId, { signal } = {}) =>
  apiRequest(`/notes/${noteId}/history`, { signal })

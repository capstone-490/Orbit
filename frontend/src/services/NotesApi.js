// Substantial AI assistance used.
// AI was used to assist with API service development, authenticated HTTP
// requests, note editing, version history retrieval, deletion,
// and response error handling.
// The implementation was reviewed and adapted by me.
import { API_BASE_URL, withAuthCredentials } from './AuthApi'

export async function getClientNotes(clientId) {
  const response = await fetch(`${API_BASE_URL}/clients/${clientId}/notes`, withAuthCredentials())

  if (!response.ok) {
    throw new Error('Unable to load client notes.')
  }

  return response.json()
}

export async function createClientNote(clientId, note) {
  const response = await fetch(
    `${API_BASE_URL}/clients/${clientId}/notes`,
    withAuthCredentials({
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(note),
    }),
  )

  if (!response.ok) {
    throw new Error('Unable to create client note.')
  }

  return response.json()
}

export async function updateClientNote(clientId, noteId, note) {
  const response = await fetch(
    `${API_BASE_URL}/clients/${clientId}/notes/${noteId}`,
    withAuthCredentials({
      method: 'PATCH',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(note),
    }),
  )

  if (!response.ok) {
    throw new Error('Unable to update client note.')
  }

  return response.json()
}

export async function getClientNoteHistory(clientId, noteId) {
  const response = await fetch(
    `${API_BASE_URL}/clients/${clientId}/notes/${noteId}/history`,
    withAuthCredentials(),
  )

  if (!response.ok) {
    throw new Error('Unable to load note history.')
  }

  return response.json()
}

export async function deleteClientNote(clientId, noteId) {
  const response = await fetch(
    `${API_BASE_URL}/clients/${clientId}/notes/${noteId}`,
    withAuthCredentials({
      method: 'DELETE',
    }),
  )

  if (!response.ok) {
    throw new Error('Unable to delete client note.')
  }
}

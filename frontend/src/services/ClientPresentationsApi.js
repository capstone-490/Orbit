// 50% or more AI-generated code

import { API_BASE_URL, withAuthCredentials } from './AuthApi'

export async function getClientPresentations(clientId) {
  const response = await fetch(
    `${API_BASE_URL}/clients/${clientId}/presentations`,
    withAuthCredentials(),
  )

  if (!response.ok) {
    throw new Error('Unable to load client presentations.')
  }

  return response.json()
}

export async function updateClientPresentationStatus(clientId, presentationSlug, status) {
  const response = await fetch(
    `${API_BASE_URL}/clients/${clientId}/presentations/${presentationSlug}`,
    withAuthCredentials({
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ status }),
    }),
  )

  if (!response.ok) {
    throw new Error('Unable to update presentation status.')
  }

  return response.json()
}

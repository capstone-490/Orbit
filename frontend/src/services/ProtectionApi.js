import { API_BASE_URL, withAuthCredentials } from './AuthApi'

async function handleResponse(response, defaultMessage) {
  if (!response.ok) {
    let message = defaultMessage

    try {
      const data = await response.json()

      if (typeof data.detail === 'string') {
        message = data.detail
      } else if (typeof data.message === 'string') {
        message = data.message
      }
    } catch {
      // Use the fallback error message if the response cannot be parsed
    }

    throw new Error(message)
  }

  return response.json()
}

export async function getProtectionNeeds(clientId) {
  const response = await fetch(
    `${API_BASE_URL}/clients/${clientId}/protection-needs`,
    withAuthCredentials(),
  )

  return handleResponse(response, 'Unable to load protection needs.')
}

export async function createProtectionNeeds(clientId, protectionNeeds) {
  const response = await fetch(
    `${API_BASE_URL}/clients/${clientId}/protection-needs`,
    withAuthCredentials({
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        protection_needs: protectionNeeds,
      }),
    }),
  )

  return handleResponse(response, 'Unable to save protection needs.')
}

export async function updateProtectionNeed(clientId, protectionId, protectionNeed) {
  const response = await fetch(
    `${API_BASE_URL}/clients/${clientId}/protection-needs/${protectionId}`,
    withAuthCredentials({
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(protectionNeed),
    }),
  )

  return handleResponse(response, 'Unable to update protection need.')
}

export async function deleteProtectionNeed(clientId, protectionId) {
  const response = await fetch(
    `${API_BASE_URL}/clients/${clientId}/protection-needs/${protectionId}`,
    withAuthCredentials({
      method: 'DELETE',
    }),
  )

  return handleResponse(response, 'Unable to delete protection need.')
}

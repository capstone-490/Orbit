import { API_BASE_URL, withAuthCredentials } from './AuthApi'

export async function getActionableIssues(clientId) {
  const response = await fetch(
    `${API_BASE_URL}/clients/${clientId}/actionable-issues`,
    withAuthCredentials(),
  )

  if (!response.ok) {
    let message = 'Unable to load actionable issues.'

    try {
      const data = await response.json()

      if (typeof data.detail === 'string') {
        message = data.detail
      } else if (typeof data.message === 'string') {
        message = data.message
      }
    } catch {
      // Use the fallback error message
    }

    throw new Error(message)
  }

  return response.json()
}

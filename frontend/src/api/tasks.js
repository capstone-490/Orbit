import { getBrowserTimezone } from '../constants/enums'
import { apiRequest } from './client'

export const listTasks = ({
  client_id,
  task_type,
  category,
  task_status,
  priority,
  user_timezone = getBrowserTimezone(),
  limit = 100,
  offset = 0,
  signal,
} = {}) =>
  apiRequest('/tasks', {
    query: { client_id, task_type, category, task_status, priority, user_timezone, limit, offset },
    signal,
  })

export const getTask = (taskId, { user_timezone = getBrowserTimezone(), signal } = {}) =>
  apiRequest(`/tasks/${taskId}`, { query: { user_timezone }, signal })

export const createTask = (payload, user_timezone = getBrowserTimezone()) =>
  apiRequest('/tasks', { method: 'POST', query: { user_timezone }, body: payload })

export const updateTask = (taskId, payload, user_timezone = getBrowserTimezone()) =>
  apiRequest(`/tasks/${taskId}`, { method: 'PATCH', query: { user_timezone }, body: payload })

export const deleteTask = (taskId) => apiRequest(`/tasks/${taskId}`, { method: 'DELETE' })

export const listPriorityActions = ({
  limit = 5,
  user_timezone = getBrowserTimezone(),
  signal,
} = {}) => apiRequest('/priority-actions', { query: { limit, user_timezone }, signal })

export const getPriorityActionSuggestions = ({
  user_timezone = getBrowserTimezone(),
  signal,
} = {}) => apiRequest('/priority-actions/suggestions', { query: { user_timezone }, signal })

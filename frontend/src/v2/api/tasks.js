import { getBrowserTimezone } from '../constants/enums'
import { v2Request } from './client'

export const listTasks = ({
  client_id,
  task_type,
  task_status,
  priority,
  user_timezone = getBrowserTimezone(),
  limit = 100,
  offset = 0,
  signal,
} = {}) =>
  v2Request('/tasks', {
    query: { client_id, task_type, task_status, priority, user_timezone, limit, offset },
    signal,
  })

export const createTask = (payload, user_timezone = getBrowserTimezone()) =>
  v2Request('/tasks', { method: 'POST', query: { user_timezone }, body: payload })

export const updateTask = (taskId, payload, user_timezone = getBrowserTimezone()) =>
  v2Request(`/tasks/${taskId}`, { method: 'PATCH', query: { user_timezone }, body: payload })

export const deleteTask = (taskId) => v2Request(`/tasks/${taskId}`, { method: 'DELETE' })

export const listPriorityActions = ({
  limit = 5,
  user_timezone = getBrowserTimezone(),
  signal,
} = {}) => v2Request('/priority-actions', { query: { limit, user_timezone }, signal })

export const getPriorityActionSuggestions = ({
  user_timezone = getBrowserTimezone(),
  signal,
} = {}) => v2Request('/priority-actions/suggestions', { query: { user_timezone }, signal })

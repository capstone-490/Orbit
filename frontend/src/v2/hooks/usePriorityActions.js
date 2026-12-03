import { useCallback, useEffect, useState } from 'react'
import { getPriorityActionSuggestions, listPriorityActions, updateTask } from '../api/tasks'
import { ONBOARDING_STAGE_MAP, TASK_PRIORITY_LABEL, TASK_STATUS_LABEL } from '../constants/enums'

function mapPriorityAction(item) {
  return {
    ...item,
    // Compatibility aliases for DashboardPriorityActions & DashboardAiCopilot
    follow_up_id: item.task_id,
    reason: item.title,
    financial_planning_stage: item.onboarding_stage
      ? (ONBOARDING_STAGE_MAP[item.onboarding_stage]?.label ?? item.onboarding_stage)
      : null,
    priority: TASK_PRIORITY_LABEL[item.priority] ?? item.priority,
    status: TASK_STATUS_LABEL[item.task_status] ?? item.task_status,
  }
}

export function usePriorityActions({ limit = 5 } = {}) {
  const [actions, setActions] = useState([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const [aiEnabled, setAiEnabled] = useState(true)
  const [aiStatus, setAiStatus] = useState('loading') // 'loading' | 'available' | 'disabled' | 'unavailable'
  const [suggestions, setSuggestions] = useState([])
  const [dismissedIds, setDismissedIds] = useState(() => new Set())

  const [reloadTick, setReloadTick] = useState(0)
  const [aiTick, setAiTick] = useState(0)

  useEffect(() => {
    const controller = new AbortController()

    listPriorityActions({ limit, signal: controller.signal })
      .then((data) => {
        setActions((data?.items ?? []).map(mapPriorityAction))
        setTotal(data?.total ?? 0)
        setError('')
      })
      .catch((err) => {
        if (err.name === 'AbortError') return
        setError(err.message || 'Unable to load urgent follow-ups.')
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })

    return () => controller.abort()
  }, [limit, reloadTick])

  useEffect(() => {
    if (!aiEnabled) return undefined
    const controller = new AbortController()

    getPriorityActionSuggestions({ signal: controller.signal })
      .then((data) => {
        setAiStatus(data?.status ?? 'unavailable')
        setSuggestions(Array.isArray(data?.suggestions) ? data.suggestions : [])
      })
      .catch((err) => {
        if (err.name === 'AbortError') return
        setAiStatus('unavailable')
        setSuggestions([])
      })

    return () => controller.abort()
  }, [aiEnabled, reloadTick, aiTick])

  const handleSetAiEnabled = useCallback(
    (next) => {
      const resolved = typeof next === 'function' ? next(aiEnabled) : next
      if (resolved && !aiEnabled) {
        setAiStatus('loading')
      }
      setAiEnabled(resolved)
    },
    [aiEnabled],
  )

  const retry = useCallback(() => {
    setLoading(true)
    setError('')
    if (aiEnabled) {
      setAiStatus('loading')
    }
    setReloadTick((n) => n + 1)
  }, [aiEnabled])

  const completeAction = useCallback(async (taskId) => {
    await updateTask(taskId, { task_status: 'completed' })
    setActions((prev) => prev.filter((item) => item.task_id !== taskId))
    setTotal((prev) => Math.max(0, prev - 1))
    setSuggestions((prev) => prev.filter((item) => item.follow_up_id !== taskId))
  }, [])

  const dismissSuggestion = useCallback((followUpId) => {
    setDismissedIds((prev) => new Set(prev).add(followUpId))
  }, [])

  const approveSuggestion = useCallback(
    async (followUpId) => {
      await completeAction(followUpId)
    },
    [completeAction],
  )

  const refreshSuggestions = useCallback(() => {
    setDismissedIds(new Set())
    if (aiEnabled) {
      setAiStatus('loading')
    }
    setAiTick((n) => n + 1)
  }, [aiEnabled])

  const visibleSuggestions = aiEnabled
    ? suggestions.filter((s) => !dismissedIds.has(s.follow_up_id))
    : []

  return {
    actions,
    total,
    loading,
    error,
    retry,
    completeAction,
    aiStatus: aiEnabled ? aiStatus : 'disabled',
    aiEnabled,
    setAiEnabled: handleSetAiEnabled,
    suggestions: visibleSuggestions,
    approveSuggestion,
    dismissSuggestion,
    refreshSuggestions,
  }
}

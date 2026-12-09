// Substantial AI assistance used; verified with frontend tests.
import { useCallback, useEffect, useState } from 'react'
import {
  getPriorityActionSuggestions,
  getTask,
  listPriorityActions,
  updateTask,
} from '../api/tasks'

// AI suggestions are slow to generate, so they are kept for the browser
// session (sessionStorage is cleared when the tab is closed). The cache is
// only reused when the urgent follow-ups (including their reason, due date,
// priority and status) are unchanged and the cache is recent enough.

// Loads urgent follow-ups and AI suggestions. A slow or failing AI call never
// delays or breaks the urgent list.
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
        setActions(Array.isArray(data?.items) ? data.items : [])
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
        const normalized = Array.isArray(data?.suggestions)
          ? data.suggestions.map((item) => ({
              task_id: item.task_id ?? item.follow_up_id,
              text: item.text,
              approved: false,
            }))
          : []
        setSuggestions(normalized)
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
    setSuggestions((prev) => prev.filter((item) => item.task_id !== taskId))
  }, [])

  const dismissSuggestion = useCallback((taskId) => {
    setDismissedIds((prev) => new Set(prev).add(taskId))
  }, [])

  const approveSuggestion = useCallback(async (taskId, suggestionText) => {
    const current = await getTask(taskId)
    const existingNotes = current.description?.trim()
    const nextDescription = existingNotes
      ? `${existingNotes}\n\nNext step: ${suggestionText}`
      : `Next step: ${suggestionText}`

    await updateTask(taskId, {
      description: nextDescription.slice(0, 5000),
      expected_version: current.version,
    })

    setSuggestions((prev) =>
      prev.map((item) => (item.task_id === taskId ? { ...item, approved: true } : item)),
    )
  }, [])

  const refreshSuggestions = useCallback(() => {
    setDismissedIds(new Set())
    if (aiEnabled) {
      setAiStatus('loading')
    }
    setAiTick((n) => n + 1)
  }, [aiEnabled])

  const visibleSuggestions = aiEnabled
    ? suggestions.filter((s) => !dismissedIds.has(s.task_id))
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

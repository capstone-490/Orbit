// Substantial AI assistance used; verified with frontend tests.
import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  getPriorityActionSuggestions,
  getTask,
  listPriorityActions,
  updateTask,
} from '../api/tasks'

export const AI_PREFERENCE_KEY = 'orbit_ai_copilot_enabled'
export const SUGGESTION_CACHE_KEY = 'orbit_priority_action_suggestions_cache'
export const SUGGESTION_CACHE_TTL_MS = 10 * 60 * 1000

function readAiPreference() {
  try {
    return window.localStorage.getItem(AI_PREFERENCE_KEY) !== 'false'
  } catch {
    return true
  }
}

function writeAiPreference(enabled) {
  try {
    window.localStorage.setItem(AI_PREFERENCE_KEY, String(enabled))
  } catch {
    // Ignore storage quota / private-mode errors.
  }
}

function buildActionKeys(items) {
  return items.map((action) =>
    JSON.stringify([
      action.task_id,
      action.title,
      action.due_date,
      action.priority,
      action.task_status,
    ]),
  )
}

function readSuggestionCache() {
  try {
    const raw = window.sessionStorage.getItem(SUGGESTION_CACHE_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw)
    return parsed && typeof parsed === 'object' ? parsed : null
  } catch {
    return null
  }
}

function writeSuggestionCache(entry) {
  try {
    window.sessionStorage.setItem(SUGGESTION_CACHE_KEY, JSON.stringify(entry))
  } catch {
    // Ignore storage quota / private-mode errors.
  }
}

function normalizeSuggestion(item) {
  const suggestion = {
    task_id: item.task_id ?? item.follow_up_id,
    text: item.text,
  }
  if (item.approved) suggestion.approved = true
  return suggestion
}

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
  const [actionsFailed, setActionsFailed] = useState(false)
  const [error, setError] = useState('')

  const [aiEnabled, setAiEnabledState] = useState(readAiPreference)
  const [aiState, setAiState] = useState({
    key: null,
    status: 'loading',
    suggestions: [],
  })
  const [dismissedIds, setDismissedIds] = useState(() => new Set())
  const [reloadTick, setReloadTick] = useState(0)
  const [aiRefreshTick, setAiRefreshTick] = useState(0)

  const actionKeys = useMemo(() => buildActionKeys(actions), [actions])
  const actionKeysSig = useMemo(() => JSON.stringify(actionKeys), [actionKeys])
  const currentAiKey = `${actionKeysSig}|${aiRefreshTick}`

  useEffect(() => {
    const controller = new AbortController()

    listPriorityActions({ limit, signal: controller.signal })
      .then((data) => {
        setActions(Array.isArray(data?.items) ? data.items : [])
        setTotal(data?.total ?? 0)
        setActionsFailed(false)
        setError('')
      })
      .catch((err) => {
        if (err.name === 'AbortError') return
        setActionsFailed(true)
        setError('Could not load urgent follow-ups.')
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })

    return () => controller.abort()
  }, [limit, reloadTick])

  useEffect(() => {
    if (!aiEnabled || loading || actionsFailed) return undefined

    const controller = new AbortController()
    const cached = readSuggestionCache()
    const forceRefresh = aiRefreshTick > 0
    const cacheValid =
      !forceRefresh &&
      cached &&
      cached.status === 'available' &&
      Date.now() - cached.savedAt <= SUGGESTION_CACHE_TTL_MS &&
      JSON.stringify(cached.actionKeys) === actionKeysSig

    async function loadSuggestions() {
      if (cacheValid) {
        await Promise.resolve()
        if (controller.signal.aborted) return
        const approvedSet = new Set(cached.approvedIds ?? [])
        const dismissedSet = new Set(cached.dismissedIds ?? cached.handledIds ?? [])
        setDismissedIds(dismissedSet)
        setAiState({
          key: currentAiKey,
          status: 'available',
          suggestions: (cached.suggestions ?? []).map((item) => {
            const normalized = normalizeSuggestion(item)
            return approvedSet.has(normalized.task_id)
              ? { ...normalized, approved: true }
              : normalized
          }),
        })
        return
      }

      const carriedDismissed = forceRefresh
        ? new Set()
        : new Set(cached?.dismissedIds ?? cached?.handledIds ?? [])
      const carriedApproved = forceRefresh ? new Set() : new Set(cached?.approvedIds ?? [])

      try {
        const data = await getPriorityActionSuggestions({ signal: controller.signal })
        if (controller.signal.aborted) return

        const nextStatus = data?.status ?? 'unavailable'
        const normalized = Array.isArray(data?.suggestions)
          ? data.suggestions.map((item) => {
              const s = normalizeSuggestion(item)
              return carriedApproved.has(s.task_id) ? { ...s, approved: true } : s
            })
          : []

        setDismissedIds(carriedDismissed)
        setAiState({
          key: currentAiKey,
          status: nextStatus,
          suggestions: normalized,
        })

        if (nextStatus === 'available') {
          writeSuggestionCache({
            savedAt: Date.now(),
            actionKeys,
            status: 'available',
            suggestions: normalized,
            dismissedIds: Array.from(carriedDismissed),
            approvedIds: Array.from(carriedApproved),
          })
        }
      } catch (err) {
        if (err.name === 'AbortError') return
        setAiState({
          key: currentAiKey,
          status: 'unavailable',
          suggestions: [],
        })
      }
    }

    void loadSuggestions()
    return () => controller.abort()
  }, [aiEnabled, loading, actionsFailed, actionKeys, actionKeysSig, aiRefreshTick, currentAiKey])

  const setAiEnabled = useCallback(
    (next) => {
      const resolved = typeof next === 'function' ? next(aiEnabled) : Boolean(next)
      writeAiPreference(resolved)
      setAiEnabledState(resolved)
    },
    [aiEnabled],
  )

  const retry = useCallback(() => {
    setLoading(true)
    setActionsFailed(false)
    setError('')
    setReloadTick((n) => n + 1)
  }, [])

  const completeAction = useCallback(
    async (taskId) => {
      await updateTask(taskId, { task_status: 'completed' })

      const nextActions = actions.filter((item) => item.task_id !== taskId)
      const nextKeys = buildActionKeys(nextActions)
      const nextAiKey = `${JSON.stringify(nextKeys)}|${aiRefreshTick}`

      const cached = readSuggestionCache()
      if (cached && cached.status === 'available') {
        writeSuggestionCache({
          ...cached,
          actionKeys: nextKeys,
          suggestions: (cached.suggestions ?? []).filter(
            (item) => (item.task_id ?? item.follow_up_id) !== taskId,
          ),
        })
      }

      setActions(nextActions)
      setTotal((prev) => Math.max(0, prev - 1))
      setAiState((prev) => ({
        ...prev,
        key: nextAiKey,
        suggestions: prev.suggestions.filter((item) => item.task_id !== taskId),
      }))
    },
    [actions, aiRefreshTick],
  )

  const dismissSuggestion = useCallback((taskId) => {
    setDismissedIds((prev) => {
      const next = new Set(prev)
      next.add(taskId)
      const cached = readSuggestionCache()
      if (cached) {
        writeSuggestionCache({
          ...cached,
          dismissedIds: Array.from(next),
        })
      }
      return next
    })
  }, [])

  const approveSuggestion = useCallback(async (taskId, suggestionText) => {
    const current = await getTask(taskId)
    const existingNotes = current.description?.trim()
    const entry = `AI-suggested next step (approved): ${suggestionText}`
    const nextDescription = existingNotes ? `${existingNotes}\n\n${entry}` : entry

    const patch = { description: nextDescription.slice(0, 5000) }
    if (current.version != null) patch.expected_version = current.version

    await updateTask(taskId, patch)

    setAiState((prev) => ({
      ...prev,
      suggestions: prev.suggestions.map((item) =>
        item.task_id === taskId ? { ...item, approved: true } : item,
      ),
    }))

    const cached = readSuggestionCache()
    if (cached) {
      const approvedIds = new Set(cached.approvedIds ?? [])
      approvedIds.add(taskId)
      writeSuggestionCache({
        ...cached,
        approvedIds: Array.from(approvedIds),
      })
    }
  }, [])

  const refreshSuggestions = useCallback(() => {
    setDismissedIds(new Set())
    if (aiEnabled) {
      setAiRefreshTick((n) => n + 1)
    }
  }, [aiEnabled])

  let derivedAiStatus = aiState.status
  if (!aiEnabled) {
    derivedAiStatus = 'off'
  } else if (loading) {
    derivedAiStatus = 'loading'
  } else if (actionsFailed) {
    derivedAiStatus = 'unavailable'
  } else if (aiState.key !== currentAiKey) {
    derivedAiStatus = 'loading'
  }

  const visibleSuggestions =
    aiEnabled && !loading && !actionsFailed && aiState.key === currentAiKey
      ? aiState.suggestions.filter((s) => !dismissedIds.has(s.task_id))
      : []

  return {
    actions,
    total,
    loading,
    error,
    retry,
    completeAction,
    aiStatus: derivedAiStatus,
    aiEnabled,
    setAiEnabled,
    suggestions: visibleSuggestions,
    approveSuggestion,
    dismissSuggestion,
    refreshSuggestions,
  }
}

// 50% or more AI-generated code
import { useCallback, useEffect, useMemo, useState } from 'react'
import { FeatureFlagsContext } from './useFeatureFlags'

// Default to same-origin relative paths so Vite's dev proxy shares HttpOnly cookies
// across v1 and v2. Override with VITE_API_ORIGIN only when running without the proxy.
const API_ORIGIN = (import.meta.env.VITE_API_ORIGIN || '').replace(/\/$/, '')
const API_V1_BASE = import.meta.env.VITE_API_URL || `${API_ORIGIN}/api/v1`
const API_V2_BASE = import.meta.env.VITE_API_V2_URL || `${API_ORIGIN}/api/v2`
const DEV_STORAGE_KEY = 'orbit_dev_flag_overrides'
const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

function readStoredOverrides() {
  try {
    const parsed = JSON.parse(localStorage.getItem(DEV_STORAGE_KEY) || '{}')
    return parsed && typeof parsed === 'object' ? parsed : {}
  } catch {
    return {}
  }
}

function readDevOverrides() {
  if (!import.meta.env.DEV) return {}
  const overrides = { ...readStoredOverrides() }
  const params = new URLSearchParams(window.location.search)
  for (const [key, val] of params.entries()) {
    if (key.startsWith('ff_')) {
      overrides[key.slice(3)] = val === '1' || val.toLowerCase() === 'true'
    }
  }
  return overrides
}

async function ensureSessionForVersion(targetVersion) {
  const meUrl = targetVersion === 'v2' ? `${API_V2_BASE}/auth/me` : `${API_V1_BASE}/auth/me`
  const bridgeUrl =
    targetVersion === 'v2' ? `${API_V2_BASE}/auth/bridge` : `${API_V1_BASE}/auth/bridge`

  try {
    const check = await fetch(meUrl, { credentials: 'include' })
    if (check.ok) return true
    if (check.status !== 401) return false

    const bridged = await fetch(bridgeUrl, {
      method: 'POST',
      credentials: 'include',
    })
    return bridged.ok
  } catch {
    return false
  }
}

function sanitizeVersionedRoute(targetVersion) {
  // Prevent 422/404 crashes when toggling while on a numeric v1 ID or UUID v2 ID route.
  const match = window.location.pathname.match(/^\/clients\/([^/]+)$/)
  if (!match) return
  const idParam = match[1]
  const isUuid = UUID_RE.test(idParam)
  if ((targetVersion === 'v2' && !isUuid) || (targetVersion === 'v1' && isUuid)) {
    window.history.replaceState(null, '', '/clients')
    window.dispatchEvent(new PopStateEvent('popstate'))
  }
}

async function fetchFeatureFlags(signal) {
  const res = await fetch(`${API_V2_BASE}/feature-flags`, {
    credentials: 'include',
    signal,
  })
  if (!res.ok) return null
  return res.json()
}

export function FeatureFlagsProvider({ children }) {
  const [serverFlags, setServerFlags] = useState({})
  const [serverVariants, setServerVariants] = useState({})
  const [devOverrides, setDevOverrides] = useState(readDevOverrides)
  const [loading, setLoading] = useState(true)
  const [switching, setSwitching] = useState(false)

  const refreshFlags = useCallback(async () => {
    try {
      const data = await fetchFeatureFlags()
      if (data?.flags) setServerFlags(data.flags)
      if (data?.variants) setServerVariants(data.variants)
    } catch {
      // Keep last-known flag values on transient network failure.
    }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    fetchFeatureFlags(controller.signal)
      .then((data) => {
        if (controller.signal.aborted || !data) return
        if (data.flags) setServerFlags(data.flags)
        if (data.variants) setServerVariants(data.variants)
      })
      .catch(() => {})
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [])

  const setDevOverride = useCallback(
    async (name, value) => {
      if (!import.meta.env.DEV) return

      const currentEffective =
        name in devOverrides ? Boolean(devOverrides[name]) : Boolean(serverFlags[name] ?? false)
      const nextEffective = value === null ? Boolean(serverFlags[name] ?? false) : Boolean(value)

      if (name === 'use_v2_workspace' && nextEffective !== currentEffective) {
        const targetVersion = nextEffective ? 'v2' : 'v1'
        setSwitching(true)
        try {
          // Silently bridge HttpOnly cookies before mounting the new workspace version.
          await ensureSessionForVersion(targetVersion)
          sanitizeVersionedRoute(targetVersion)
        } finally {
          setSwitching(false)
        }
      }

      const nextOverrides = { ...devOverrides }
      if (value === null) {
        delete nextOverrides[name]
      } else {
        nextOverrides[name] = Boolean(value)
      }
      try {
        localStorage.setItem(DEV_STORAGE_KEY, JSON.stringify(nextOverrides))
      } catch {
        // Ignore storage quota / private-mode errors.
      }
      setDevOverrides(nextOverrides)
    },
    [devOverrides, serverFlags],
  )

  const value = useMemo(
    () => ({
      loading,
      switching,
      serverFlags,
      serverVariants,
      devOverrides,
      refreshFlags,
      setDevOverride,
      isEnabled: (name, fallback = false) => {
        if (import.meta.env.DEV && name in devOverrides) {
          return Boolean(devOverrides[name])
        }
        return serverFlags[name] ?? fallback
      },
      getVariant: (name, fallback = 'A') => serverVariants[name] ?? fallback,
    }),
    [loading, switching, serverFlags, serverVariants, devOverrides, refreshFlags, setDevOverride],
  )

  return <FeatureFlagsContext.Provider value={value}>{children}</FeatureFlagsContext.Provider>
}

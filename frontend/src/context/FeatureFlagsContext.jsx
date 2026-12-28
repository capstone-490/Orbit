import { useCallback, useEffect, useMemo, useState } from 'react'
import { listFeatureFlags } from '../api/featureFlags'
import { FeatureFlagsContext } from './useFeatureFlags'

const DEV_STORAGE_KEY = 'orbit_dev_flag_overrides'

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

export function FeatureFlagsProvider({ children }) {
  const [serverFlags, setServerFlags] = useState({})
  const [serverVariants, setServerVariants] = useState({})
  const [devOverrides, setDevOverrides] = useState(readDevOverrides)
  const [loading, setLoading] = useState(true)

  const refreshFlags = useCallback(async () => {
    try {
      const data = await listFeatureFlags()
      if (data?.flags) setServerFlags(data.flags)
      if (data?.variants) setServerVariants(data.variants)
    } catch {
      // Keep last-known flag values on transient network failure.
    }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    listFeatureFlags({ signal: controller.signal })
      .then((data) => {
        if (data?.flags) setServerFlags(data.flags)
        if (data?.variants) setServerVariants(data.variants)
      })
      .catch(() => {})
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [])

  const setDevOverride = useCallback(
    (name, value) => {
      if (!import.meta.env.DEV) return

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
    [devOverrides],
  )

  const value = useMemo(
    () => ({
      loading,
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
    [loading, serverFlags, serverVariants, devOverrides, refreshFlags, setDevOverride],
  )

  return <FeatureFlagsContext.Provider value={value}>{children}</FeatureFlagsContext.Provider>
}

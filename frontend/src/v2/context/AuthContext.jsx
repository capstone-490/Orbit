import { useCallback, useEffect, useMemo, useState } from 'react'
import { useFeatureFlags } from '../../context/useFeatureFlags'
import { getCurrentAdvisor, logoutAdvisor } from '../api/auth'
import { V2AuthContext } from './useV2Auth'

export function V2AuthProvider({ children }) {
  const { refreshFlags } = useFeatureFlags()
  const [advisor, setAdvisor] = useState(null)
  const [status, setStatus] = useState('loading') // 'loading' | 'authenticated' | 'unauthenticated'

  useEffect(() => {
    let active = true

    getCurrentAdvisor()
      .then((session) => {
        if (!active) return
        setAdvisor(session)
        setStatus('authenticated')
      })
      .catch(() => {
        if (!active) return
        setAdvisor(null)
        setStatus('unauthenticated')
      })

    return () => {
      active = false
    }
  }, [])

  // Explicit imperative refresh (e.g., after login or profile update)
  const refreshSession = useCallback(async () => {
    setStatus('loading')
    try {
      const session = await getCurrentAdvisor()
      setAdvisor(session)
      setStatus('authenticated')
      return session
    } catch {
      setAdvisor(null)
      setStatus('unauthenticated')
      return null
    }
  }, [])

  const signOut = useCallback(async () => {
    try {
      await logoutAdvisor()
    } finally {
      await refreshFlags?.()
      setAdvisor(null)
      setStatus('unauthenticated')
    }
  }, [refreshFlags])

  const value = useMemo(
    () => ({ advisor, status, setAdvisor, refreshSession, signOut }),
    [advisor, status, refreshSession, signOut],
  )
  return <V2AuthContext.Provider value={value}>{children}</V2AuthContext.Provider>
}

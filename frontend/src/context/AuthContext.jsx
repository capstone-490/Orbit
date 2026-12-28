import { useCallback, useEffect, useMemo, useState } from 'react'
import { getCurrentAdvisor, logoutAdvisor } from '../api/auth'
import { AuthContext } from './useAuth'
import { useFeatureFlags } from './useFeatureFlags'

export function AuthProvider({ children }) {
  const { refreshFlags } = useFeatureFlags()
  const [advisor, setAdvisor] = useState(null)
  const [status, setStatus] = useState('loading') // 'loading' | 'authenticated' | 'unauthenticated'

  useEffect(() => {
    const controller = new AbortController()

    getCurrentAdvisor({ signal: controller.signal })
      .then((session) => {
        setAdvisor(session)
        setStatus('authenticated')
      })
      .catch((err) => {
        if (err.name === 'AbortError') return
        setAdvisor(null)
        setStatus('unauthenticated')
      })

    return () => controller.abort()
  }, [])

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

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

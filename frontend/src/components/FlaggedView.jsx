import { Suspense } from 'react'
import { useFeatureFlag, useFeatureFlags } from '../context/useFeatureFlags'

export function FlaggedView({
  flag = 'use_v2_workspace',
  v1: V1Component,
  v2: V2Component,
  fallback = <p role="status">Loading...</p>,
  ...props
}) {
  const { enabled, loading } = useFeatureFlag(flag)
  const { switching } = useFeatureFlags()

  if (loading || switching) return fallback

  const Active = enabled ? V2Component : V1Component
  const versionKey = enabled ? 'v2' : 'v1'

  return (
    <Suspense fallback={fallback}>
      <Active key={versionKey} {...props} />
    </Suspense>
  )
}

import { createContext, useContext } from 'react'

export const V2AuthContext = createContext(null)

export function useV2Auth() {
  const ctx = useContext(V2AuthContext)
  if (!ctx) {
    throw new Error('useV2Auth must be used inside V2AuthProvider')
  }
  return ctx
}

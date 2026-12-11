import { Navigate, Outlet } from 'react-router-dom'
import { V2AuthProvider } from '../../context/AuthContext'
import { useV2Auth } from '../../context/useV2Auth'
import Navbar from './Navbar'

function AdvisorShell() {
  const { advisor, status, signOut } = useV2Auth()

  if (status === 'loading') return <p role="status">Checking session...</p>
  if (status !== 'authenticated' || !advisor) return <Navigate to="/login" replace />

  return (
    <div className="advisor-layout">
      <Navbar
        user={{
          name: advisor.display_name,
          email: advisor.email,
          role: 'Advisor',
        }}
        onSignOut={signOut}
      />
      <Outlet />
    </div>
  )
}

export default function AdvisorLayout() {
  return (
    <V2AuthProvider>
      <AdvisorShell />
    </V2AuthProvider>
  )
}

// Substantial AI assistance used; verified with frontend tests and production build.
import { Navigate, Outlet } from 'react-router-dom'
import { AuthProvider } from '../../context/AuthContext'
import { useAuth } from '../../context/useAuth'
import Navbar from './Navbar'

function AdvisorShell() {
  const { advisor, status, signOut } = useAuth()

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
    <AuthProvider>
      <AdvisorShell />
    </AuthProvider>
  )
}

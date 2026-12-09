// Substantial AI assistance used; verified with frontend tests and production build.

import { Navigate, useParams, useSearchParams } from 'react-router-dom'

function ManageBooking() {
  const { token = '' } = useParams()
  const [searchParams] = useSearchParams()
  const publicToken = (searchParams.get('token') || searchParams.get('booking_link') || '').trim()

  const basePath = publicToken
    ? `/book-meeting/${encodeURIComponent(publicToken)}`
    : '/book-meeting'
  const hash = token ? `#cancel_token=${encodeURIComponent(token)}` : ''

  return <Navigate to={`${basePath}?action=manage${hash}`} replace />
}

export default ManageBooking

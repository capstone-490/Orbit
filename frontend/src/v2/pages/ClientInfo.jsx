import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import ClientDocuments from '../../components/client_profile/ClientDocuments'
import '../../styles/Clients.css'
import { getClient } from '../api/clients'
import ClientMeetings from '../components/client_profile/ClientMeetings'
import ClientNotes from '../components/client_profile/ClientNotes'
import ClientOverview from '../components/client_profile/ClientOverview'
import ClientTasks from '../components/client_profile/ClientTasks'
import ClientTimeline from '../components/client_profile/ClientTimeline'
import { isUuid } from '../constants/enums'

const TABS = [
  { id: 'overview', label: 'Overview', component: ClientOverview },
  { id: 'timeline', label: 'Timeline', component: ClientTimeline },
  { id: 'tasks', label: 'Tasks', component: ClientTasks },
  { id: 'meetings', label: 'Meetings', component: ClientMeetings },
  { id: 'notes', label: 'Notes', component: ClientNotes },
  { id: 'documents', label: 'Documents', component: ClientDocuments },
]

function ClientInfoContent({ clientId }) {
  const [activeTab, setActiveTab] = useState('overview')
  const [client, setClient] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()

    getClient(clientId, { signal: controller.signal })
      .then((data) => {
        setClient(data)
        setError('')
      })
      .catch((fetchError) => {
        if (fetchError.name === 'AbortError') return
        setError(
          fetchError.status === 404
            ? 'Client not found.'
            : fetchError.message || 'Unable to load client information.',
        )
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })

    return () => controller.abort()
  }, [clientId])

  if (loading) {
    return (
      <main className="client-info-page">
        <p role="status">Loading client information...</p>
      </main>
    )
  }

  if (error || !client) {
    return (
      <main className="client-info-page">
        <Link className="client-info-back" to="/clients">
          ‹ Back to clients
        </Link>
        <p className="clients-error" role="alert">
          {error || 'Client not found.'}
        </p>
      </main>
    )
  }

  const initials = client.display_name
    .trim()
    .split(/\s+/)
    .map((part) => part[0])
    .slice(0, 2)
    .join('')
    .toUpperCase()

  const ActiveTab = TABS.find((tab) => tab.id === activeTab)?.component ?? ClientOverview

  return (
    <main className="client-info-page">
      <Link className="client-info-back" to="/clients">
        ‹ Back to clients
      </Link>

      <section className="client-info-card" aria-labelledby="client-info-title">
        <div className="client-info-header">
          <div className="client-avatar client-info-avatar" aria-hidden="true">
            {initials}
          </div>
          <div>
            <p className="client-info-eyebrow">Client profile</p>
            <h1 id="client-info-title">{client.display_name}</h1>
          </div>
        </div>

        <div className="client-profile-tabs" role="tablist" aria-label="Client profile sections">
          {TABS.map(({ id, label }) => (
            <button
              type="button"
              className="client-profile-tab"
              id={`client-profile-tab-${id}`}
              role="tab"
              aria-selected={activeTab === id}
              aria-controls="client-profile-panel"
              tabIndex={activeTab === id ? 0 : -1}
              key={id}
              onClick={() => setActiveTab(id)}
              onKeyDown={(event) => {
                const currentIndex = TABS.findIndex((tab) => tab.id === activeTab)
                let nextIndex
                if (event.key === 'ArrowRight') nextIndex = (currentIndex + 1) % TABS.length
                else if (event.key === 'ArrowLeft')
                  nextIndex = (currentIndex - 1 + TABS.length) % TABS.length
                else if (event.key === 'Home') nextIndex = 0
                else if (event.key === 'End') nextIndex = TABS.length - 1
                else return
                event.preventDefault()
                setActiveTab(TABS[nextIndex].id)
                document.getElementById(`client-profile-tab-${TABS[nextIndex].id}`)?.focus()
              }}
            >
              {label}
            </button>
          ))}
        </div>

        <div
          className="client-profile-panel"
          id="client-profile-panel"
          role="tabpanel"
          aria-labelledby={`client-profile-tab-${activeTab}`}
        >
          <ActiveTab client={client} clientId={client.id} onClientUpdated={setClient} />
        </div>
      </section>
    </main>
  )
}

export default function ClientInfo() {
  const { clientId } = useParams()

  // Guard against stale numeric v1 URLs or malformed IDs before hitting FastAPI UUID parsing
  if (!isUuid(clientId)) {
    return (
      <main className="client-info-page">
        <Link className="client-info-back" to="/clients">
          ‹ Back to clients
        </Link>
        <p className="clients-error" role="alert">
          Client not found.
        </p>
      </main>
    )
  }

  return <ClientInfoContent key={clientId} clientId={clientId} />
}

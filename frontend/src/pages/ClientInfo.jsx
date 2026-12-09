import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { getClient, updateClient } from '../api/clients'
import { getFinancialSummary, upsertFinancialSummary } from '../api/financials'
import ClientDocuments from '../components/client_profile/ClientDocuments'
import ClientFormModal from '../components/client_profile/ClientFormModal'
import ClientMeetings from '../components/client_profile/ClientMeetings'
import ClientNotes from '../components/client_profile/ClientNotes'
import ClientOverview from '../components/client_profile/ClientOverview'
import ClientSnapshot from '../components/client_profile/ClientSnapshot'
import ClientTasks from '../components/client_profile/ClientTasks'
import ClientTimeline from '../components/client_profile/ClientTimeline'
import { isUuid } from '../constants/enums'
import '../styles/Clients.css'

const TABS = [
  { id: 'overview', label: 'Overview', component: ClientOverview },
  { id: 'timeline', label: 'Timeline', component: ClientTimeline },
  { id: 'financial-snapshot', label: 'Financial Snapshot', component: ClientSnapshot },
  { id: 'tasks', label: 'Tasks', component: ClientTasks },
  { id: 'meetings', label: 'Meetings', component: ClientMeetings },
  { id: 'notes', label: 'Notes', component: ClientNotes },
  { id: 'documents', label: 'Documents', component: ClientDocuments },
]

function ClientInfoContent({ clientId }) {
  const [activeTab, setActiveTab] = useState('overview')
  const [client, setClient] = useState(null)
  const [financialSummary, setFinancialSummary] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [formError, setFormError] = useState('')
  const [saving, setSaving] = useState(false)
  const [editing, setEditing] = useState(false)
  const [success, setSuccess] = useState('')

  useEffect(() => {
    const controller = new AbortController()

    Promise.all([
      getClient(clientId, { signal: controller.signal }),
      getFinancialSummary(clientId, { signal: controller.signal }).catch(() => null),
    ])
      .then(([clientData, summaryData]) => {
        setClient(clientData)
        setFinancialSummary(summaryData)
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

  const closeEditModal = () => {
    if (saving) return
    setEditing(false)
    setFormError('')
  }

  const handleUpdateClient = async ({
    clientPayload,
    summaryPayload,
    hasClientChanges,
    hasSummaryChanges,
  }) => {
    if (saving) return
    setFormError('')
    setSuccess('')

    if (!hasClientChanges && !hasSummaryChanges) {
      setFormError('Enter at least one profile change before saving.')
      return
    }

    setSaving(true)
    try {
      if (hasClientChanges) {
        const updatedClient = await updateClient(clientId, clientPayload)
        setClient((current) => ({ ...current, ...updatedClient }))
      }

      if (hasSummaryChanges) {
        const updatedSummary = await upsertFinancialSummary(clientId, summaryPayload)
        setFinancialSummary(updatedSummary)
      }

      setEditing(false)
      setSuccess('Client profile updated successfully.')
    } catch (updateError) {
      setFormError(updateError.message || 'Unable to update client information.')
    } finally {
      setSaving(false)
    }
  }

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
        {success && (
          <p role="status" className="client-profile-success">
            {success}
          </p>
        )}
        <div className="client-info-header">
          <div className="client-avatar client-info-avatar" aria-hidden="true">
            {initials}
          </div>
          <div>
            <p className="client-info-eyebrow">Client profile</p>
            <h1 id="client-info-title">{client.display_name}</h1>
          </div>
          <button
            type="button"
            className="client-info-edit"
            onClick={() => {
              setFormError('')
              setSuccess('')
              setEditing(true)
            }}
          >
            Edit profile
          </button>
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
          <ActiveTab
            client={client}
            clientId={client.id}
            financialSummary={financialSummary}
            onClientUpdated={setClient}
          />
        </div>
      </section>

      {editing && (
        <ClientFormModal
          mode="edit"
          client={client}
          financialSummary={financialSummary}
          error={formError}
          onClose={closeEditModal}
          onSubmit={handleUpdateClient}
          saving={saving}
        />
      )}
    </main>
  )
}

function ClientInfo() {
  const { clientId } = useParams()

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

export default ClientInfo

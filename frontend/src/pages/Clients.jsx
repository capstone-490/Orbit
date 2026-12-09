// Substantial AI assistance used; verified with frontend tests and production build.
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { createClient, listClients } from '../api/clients'
import { upsertFinancialSummary } from '../api/financials'
import ClientFormModal from '../components/client_profile/ClientFormModal'
import '../styles/Clients.css'

function Clients() {
  const [search, setSearch] = useState('')
  const [clients, setClients] = useState([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [formError, setFormError] = useState('')
  const [success, setSuccess] = useState('')
  const [saving, setSaving] = useState(false)
  const [showAddClient, setShowAddClient] = useState(false)

  useEffect(() => {
    const controller = new AbortController()

    listClients({ limit: 200, signal: controller.signal })
      .then((data) => {
        setClients(data)
        setLoadError('')
      })
      .catch((error) => {
        if (error.name === 'AbortError') return
        setLoadError(error.message || 'Failed to load clients.')
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })

    return () => controller.abort()
  }, [])

  useEffect(() => {
    if (!success) return undefined
    const timer = setTimeout(() => setSuccess(''), 3000)
    return () => clearTimeout(timer)
  }, [success])

  const filteredClients = clients.filter((client) => {
    const term = search.trim().toLowerCase()
    if (!term) return true
    return (
      client.display_name.toLowerCase().includes(term) ||
      (client.email ?? '').toLowerCase().includes(term)
    )
  })

  const closeModal = () => {
    if (saving) return
    setShowAddClient(false)
    setFormError('')
  }

  const handleAddClient = async ({ clientPayload, summaryPayload, hasSummaryChanges }) => {
    if (saving) return
    setFormError('')
    setSuccess('')
    setSaving(true)

    try {
      const created = await createClient(clientPayload)

      let summaryWarning = ''
      if (hasSummaryChanges) {
        try {
          await upsertFinancialSummary(created.id, summaryPayload)
        } catch {
          summaryWarning =
            ' (financial summary could not be saved; edit the client profile to retry)'
        }
      }

      try {
        const updatedList = await listClients({ limit: 200 })
        setClients(updatedList)
        setLoadError('')
      } catch {
        setClients((current) => [created, ...current])
        setLoadError('Client saved, but the list could not be refreshed. Reload the page.')
      }

      setShowAddClient(false)
      setSuccess(`Client "${created.display_name}" saved successfully.${summaryWarning}`)
    } catch (error) {
      setFormError(error.message || 'Failed to add client. Please check the entered information.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <main className="clients-page">
      <div className="clients-header">
        <h1>Clients</h1>

        <button
          type="button"
          className="add-client-button"
          onClick={() => {
            setFormError('')
            setSuccess('')
            setShowAddClient(true)
          }}
        >
          + Add Client
        </button>
      </div>

      <div className="clients-toolbar">
        <div className="clients-search">
          <span aria-hidden="true">⌕</span>
          <input
            type="search"
            placeholder="Search clients by name or email..."
            aria-label="Search clients"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>

        <div className="clients-filters">
          <span className="filter-button selected">All Clients ({clients.length})</span>
        </div>
      </div>

      {loading && <p role="status">Loading clients...</p>}
      {loadError && (
        <p className="clients-error" role="alert">
          {loadError}
        </p>
      )}
      {success && (
        <p role="status" style={{ color: '#166534' }}>
          {success}
        </p>
      )}

      <section className="clients-list">
        {!loading && !loadError && filteredClients.length > 0 ? (
          filteredClients.map((client) => (
            <div className="client-row" key={client.id}>
              <div className="client-info">
                <div className="client-avatar">
                  {client.display_name
                    .trim()
                    .split(/\s+/)
                    .map((part) => part[0])
                    .slice(0, 2)
                    .join('')
                    .toUpperCase()}
                </div>

                <div className="client-details">
                  <h3>{client.display_name}</h3>
                  <p>{client.email || 'No email on file'}</p>
                </div>
              </div>

              <div className="client-meeting">
                <span>No upcoming meeting</span>
              </div>

              <Link
                className="client-arrow"
                to={`/clients/${client.id}`}
                aria-label={`View ${client.display_name} information`}
              >
                <span aria-hidden="true">›</span>
              </Link>
            </div>
          ))
        ) : (
          <div className="clients-empty">
            {loading
              ? 'Loading clients...'
              : loadError
                ? 'Unable to display clients.'
                : 'No clients found.'}
          </div>
        )}
      </section>

      {showAddClient && (
        <ClientFormModal
          mode="add"
          error={formError}
          onClose={closeModal}
          onSubmit={handleAddClient}
          saving={saving}
        />
      )}
    </main>
  )
}

export default Clients

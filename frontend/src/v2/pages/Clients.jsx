import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { createClient, listClients } from '../api/clients'
import { ONBOARDING_STAGES } from '../constants/enums'
import '../../styles/Clients.css'

const isValidOptionalPhone = (value) => {
  const phone = value.trim()
  if (!phone) return true
  if (!/^\+?[\d\s().-]+$/.test(phone)) return false
  let digits = phone.replace(/\D/g, '')
  if (digits.length === 11 && digits.startsWith('1')) digits = digits.slice(1)
  return digits.length === 10 && /^[2-9]\d{2}[2-9]\d{6}$/.test(digits)
}

const emptyClient = {
  display_name: '',
  email: '',
  phone: '',
  address: '',
  date_of_birth: '',
  occupation: '',
  onboarding_stage: '',
}

export default function ClientsV2() {
  const [search, setSearch] = useState('')
  const [clients, setClients] = useState([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [formError, setFormError] = useState('')
  const [success, setSuccess] = useState('')
  const [saving, setSaving] = useState(false)
  const [showAddClient, setShowAddClient] = useState(false)
  const [newClient, setNewClient] = useState({ ...emptyClient })

  useEffect(() => {
    const controller = new AbortController()
    listClients({ signal: controller.signal })
      .then((data) => {
        setClients(data)
        setLoadError('')
      })
      .catch((err) => {
        if (err.name !== 'AbortError') setLoadError(err.message)
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [])

  const filteredClients = clients.filter((client) => {
    const term = search.trim().toLowerCase()
    if (!term) return true
    return (
      client.display_name.toLowerCase().includes(term) ||
      (client.email ?? '').toLowerCase().includes(term)
    )
  })

  const handleAddClient = async (e) => {
    e.preventDefault()
    if (saving) return
    setFormError('')
    setSuccess('')

    if (!isValidOptionalPhone(newClient.phone)) {
      setFormError('Please enter a valid Canadian or US 10-digit phone number.')
      return
    }

    setSaving(true)
    const payload = {
      display_name: newClient.display_name.trim(),
      email: newClient.email.trim() || null,
      phone: newClient.phone.trim() || null,
      address: newClient.address.trim() || null,
      date_of_birth: newClient.date_of_birth || null,
      occupation: newClient.occupation.trim() || null,
      onboarding_stage: newClient.onboarding_stage || null,
    }

    try {
      const created = await createClient(payload)
      const updatedList = await listClients()
      setClients(updatedList)
      setNewClient({ ...emptyClient })
      setShowAddClient(false)
      setSuccess(`Client "${created.display_name}" saved successfully.`)
    } catch (err) {
      setFormError(err.message)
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
        <div className="client-modal-overlay">
          <button
            type="button"
            className="client-modal-backdrop"
            aria-label="Close Add Client form"
            onClick={() => !saving && setShowAddClient(false)}
            disabled={saving}
          />
          <div
            className="client-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="add-client-title"
          >
            <div className="client-modal-header">
              <h2 id="add-client-title">Add New Client</h2>
              <button
                type="button"
                className="client-modal-close"
                aria-label="Close form"
                onClick={() => !saving && setShowAddClient(false)}
                disabled={saving}
              >
                ×
              </button>
            </div>
            <form onSubmit={handleAddClient}>
              {formError && (
                <p className="clients-error" role="alert">
                  {formError}
                </p>
              )}
              <div className="client-form-grid">
                <label>
                  Full Name *
                  <input
                    type="text"
                    name="display_name"
                    value={newClient.display_name}
                    onChange={(e) => setNewClient((p) => ({ ...p, display_name: e.target.value }))}
                    required
                  />
                </label>
                <label>
                  Email
                  <input
                    type="email"
                    name="email"
                    value={newClient.email}
                    onChange={(e) => setNewClient((p) => ({ ...p, email: e.target.value }))}
                  />
                </label>
                <label>
                  Phone Number
                  <input
                    type="tel"
                    name="phone"
                    value={newClient.phone}
                    onChange={(e) => setNewClient((p) => ({ ...p, phone: e.target.value }))}
                  />
                </label>
                <label>
                  Address
                  <input
                    type="text"
                    name="address"
                    value={newClient.address}
                    onChange={(e) => setNewClient((p) => ({ ...p, address: e.target.value }))}
                  />
                </label>
                <label>
                  Date of Birth
                  <input
                    type="date"
                    name="date_of_birth"
                    value={newClient.date_of_birth}
                    onChange={(e) => setNewClient((p) => ({ ...p, date_of_birth: e.target.value }))}
                  />
                </label>
                <label>
                  Occupation
                  <input
                    type="text"
                    name="occupation"
                    value={newClient.occupation}
                    onChange={(e) => setNewClient((p) => ({ ...p, occupation: e.target.value }))}
                  />
                </label>
                <label className="client-form-full">
                  Onboarding Stage
                  <select
                    name="onboarding_stage"
                    value={newClient.onboarding_stage}
                    onChange={(e) =>
                      setNewClient((p) => ({ ...p, onboarding_stage: e.target.value }))
                    }
                  >
                    <option value="">Select current stage</option>
                    {ONBOARDING_STAGES.map(({ value, label }) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              <div className="client-modal-actions">
                <button
                  type="button"
                  className="client-cancel-button"
                  onClick={() => !saving && setShowAddClient(false)}
                >
                  Cancel
                </button>
                <button type="submit" className="client-save-button" disabled={saving}>
                  {saving ? 'Saving...' : 'Save Client'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </main>
  )
}

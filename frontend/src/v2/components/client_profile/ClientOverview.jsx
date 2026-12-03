import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { deleteClient, updateClient } from '../../api/clients'
import { ONBOARDING_STAGE_MAP, ONBOARDING_STAGES } from '../../constants/enums'

const CLIENT_STATUS_OPTIONS = [
  { value: 'provisioning', label: 'Provisioning' },
  { value: 'active', label: 'Active' },
  { value: 'inactive', label: 'Inactive' },
  { value: 'archived', label: 'Archived' },
]

const CLIENT_STATUS_LABELS = Object.fromEntries(
  CLIENT_STATUS_OPTIONS.map(({ value, label }) => [value, label]),
)

function isValidOptionalPhone(value) {
  const phone = value.trim()
  if (!phone) return true
  if (!/^\+?[\d\s().-]+$/.test(phone)) return false
  let digits = phone.replace(/\D/g, '')
  if (digits.length === 11 && digits.startsWith('1')) digits = digits.slice(1)
  return digits.length === 10 && /^[2-9]\d{2}[2-9]\d{6}$/.test(digits)
}

function formatDateTime(iso) {
  if (!iso) return null
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return null
  return date.toLocaleString([], {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  })
}

function toFormState(client) {
  return {
    display_name: client.display_name ?? '',
    email: client.email ?? '',
    phone: client.phone ?? '',
    address: client.address ?? '',
    date_of_birth: client.date_of_birth ?? '',
    occupation: client.occupation ?? '',
    onboarding_stage: client.onboarding_stage ?? '',
    status: client.status ?? 'active',
  }
}

export default function ClientOverview({ client, onClientUpdated }) {
  const navigate = useNavigate()
  const [editing, setEditing] = useState(false)
  const [form, setForm] = useState(() => toFormState(client))
  const [saving, setSaving] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [error, setError] = useState('')

  const startEdit = () => {
    setForm(toFormState(client))
    setError('')
    setEditing(true)
  }

  const handleSave = async (event) => {
    event.preventDefault()
    if (saving) return
    setError('')

    const cleanName = form.display_name.trim()
    if (!cleanName) {
      setError('Display name is required.')
      return
    }
    if (!isValidOptionalPhone(form.phone)) {
      setError('Please enter a valid 10-digit Canadian or US phone number.')
      return
    }

    setSaving(true)
    try {
      const updated = await updateClient(client.id, {
        display_name: cleanName,
        email: form.email.trim() || null,
        phone: form.phone.trim() || null,
        address: form.address.trim() || null,
        date_of_birth: form.date_of_birth || null,
        occupation: form.occupation.trim() || null,
        onboarding_stage: form.onboarding_stage || null,
        status: form.status,
      })
      onClientUpdated?.(updated)
      setEditing(false)
    } catch (err) {
      setError(err.message || 'Unable to update client profile.')
    } finally {
      setSaving(false)
    }
  }

  const handleDelete = async () => {
    if (deleting) return
    if (!window.confirm(`Archive and remove "${client.display_name}" from your client list?`)) {
      return
    }
    setDeleting(true)
    setError('')
    try {
      await deleteClient(client.id)
      navigate('/clients', { replace: true })
    } catch (err) {
      setError(err.message || 'Unable to delete client.')
      setDeleting(false)
    }
  }

  if (editing) {
    return (
      <form className="client-overview-edit" onSubmit={(e) => void handleSave(e)}>
        {error && (
          <p className="clients-error" role="alert">
            {error}
          </p>
        )}
        <div className="client-form-grid">
          <label>
            Full Name *
            <input
              type="text"
              required
              maxLength={200}
              value={form.display_name}
              onChange={(e) => setForm((p) => ({ ...p, display_name: e.target.value }))}
            />
          </label>
          <label>
            Email
            <input
              type="email"
              value={form.email}
              onChange={(e) => setForm((p) => ({ ...p, email: e.target.value }))}
            />
          </label>
          <label>
            Phone Number
            <input
              type="tel"
              value={form.phone}
              onChange={(e) => setForm((p) => ({ ...p, phone: e.target.value }))}
            />
          </label>
          <label>
            Address
            <input
              type="text"
              value={form.address}
              onChange={(e) => setForm((p) => ({ ...p, address: e.target.value }))}
            />
          </label>
          <label>
            Date of Birth
            <input
              type="date"
              value={form.date_of_birth}
              onChange={(e) => setForm((p) => ({ ...p, date_of_birth: e.target.value }))}
            />
          </label>
          <label>
            Occupation
            <input
              type="text"
              value={form.occupation}
              onChange={(e) => setForm((p) => ({ ...p, occupation: e.target.value }))}
            />
          </label>
          <label>
            Planning Stage
            <select
              value={form.onboarding_stage}
              onChange={(e) => setForm((p) => ({ ...p, onboarding_stage: e.target.value }))}
            >
              <option value="">Not set</option>
              {ONBOARDING_STAGES.map(({ value, label }) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label>
            Status
            <select
              value={form.status}
              onChange={(e) => setForm((p) => ({ ...p, status: e.target.value }))}
            >
              {CLIENT_STATUS_OPTIONS.map(({ value, label }) => (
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
            disabled={saving}
            onClick={() => setEditing(false)}
          >
            Cancel
          </button>
          <button type="submit" className="client-save-button" disabled={saving}>
            {saving ? 'Saving...' : 'Save Changes'}
          </button>
        </div>
      </form>
    )
  }

  const stageLabel = client.onboarding_stage
    ? (ONBOARDING_STAGE_MAP[client.onboarding_stage]?.label ?? client.onboarding_stage)
    : null

  const details = [
    ['Email', client.email],
    ['Phone number', client.phone],
    ['Address', client.address],
    [
      'Age',
      client.age == null
        ? null
        : `${client.age} years${client.date_of_birth ? ` (DOB: ${client.date_of_birth})` : ''}`,
    ],
    ['Occupation', client.occupation],
    ['Planning stage', stageLabel],
    ['Status', CLIENT_STATUS_LABELS[client.status] ?? client.status],
    ['Last contacted', formatDateTime(client.last_contacted_at)],
  ]

  return (
    <section aria-label="Client overview">
      {error && (
        <p className="clients-error" role="alert">
          {error}
        </p>
      )}
      <dl className="client-profile-details">
        {details.map(([label, value]) => (
          <div className="client-profile-detail" key={label}>
            <dt>{label}</dt>
            <dd>{value || 'Not provided'}</dd>
          </div>
        ))}
      </dl>

      <div className="client-modal-actions">
        <button type="button" className="client-save-button" onClick={startEdit}>
          Edit Profile
        </button>
        <button
          type="button"
          className="client-cancel-button"
          disabled={deleting}
          onClick={() => void handleDelete()}
        >
          {deleting ? 'Removing...' : 'Delete Client'}
        </button>
      </div>
    </section>
  )
}

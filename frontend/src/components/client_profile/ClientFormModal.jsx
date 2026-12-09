import { useState } from 'react'
import {
  CLIENT_STATUSES,
  isValidOptionalNorthAmericanPhone,
  ONBOARDING_STAGES,
  RISK_TOLERANCES,
} from '../../constants/enums'

const CLIENT_FIELD_KEYS = [
  'display_name',
  'email',
  'phone',
  'address',
  'date_of_birth',
  'occupation',
  'onboarding_stage',
  'status',
]

const SUMMARY_FIELD_KEYS = ['annual_income', 'risk_tolerance', 'target_retirement_age']
const NUMBER_FIELDS = new Set(['annual_income', 'target_retirement_age'])

const emptyForm = {
  display_name: '',
  email: '',
  phone: '',
  address: '',
  date_of_birth: '',
  occupation: '',
  onboarding_stage: '',
  status: 'active',
  annual_income: '',
  risk_tolerance: '',
  target_retirement_age: '',
}

function buildInitialValues(client, financialSummary, isEditing) {
  if (!isEditing) return { ...emptyForm }
  return {
    display_name: client?.display_name ?? '',
    email: client?.email ?? '',
    phone: client?.phone ?? '',
    address: client?.address ?? '',
    date_of_birth: client?.date_of_birth ?? '',
    occupation: client?.occupation ?? '',
    onboarding_stage: client?.onboarding_stage ?? '',
    status: client?.status ?? 'active',
    annual_income:
      financialSummary?.annual_income != null ? String(financialSummary.annual_income) : '',
    risk_tolerance: financialSummary?.risk_tolerance ?? '',
    target_retirement_age:
      financialSummary?.target_retirement_age != null
        ? String(financialSummary.target_retirement_age)
        : '',
  }
}

function normalizeField(key, value) {
  const trimmed = String(value ?? '').trim()
  if (!trimmed) return null
  if (NUMBER_FIELDS.has(key)) return Number(trimmed)
  if (key === 'email') return trimmed.toLowerCase()
  return trimmed
}

function ClientFormModal({ client, financialSummary, error, mode, onClose, onSubmit, saving }) {
  const isEditing = mode === 'edit'
  const [initial] = useState(() => buildInitialValues(client, financialSummary, isEditing))
  const [values, setValues] = useState(initial)
  const [validationError, setValidationError] = useState('')

  const handleChange = (event) => {
    const { name, value } = event.target
    setValues((current) => ({ ...current, [name]: value }))
    setValidationError('')
  }

  const handleSubmit = (event) => {
    event.preventDefault()

    if (!values.display_name.trim()) {
      setValidationError('Full name is required.')
      return
    }

    if (!isValidOptionalNorthAmericanPhone(values.phone)) {
      setValidationError('Please enter a valid 10-digit Canadian or US phone number.')
      return
    }

    if (values.date_of_birth) {
      const birthDate = new Date(`${values.date_of_birth}T00:00:00`)
      const today = new Date()
      if (
        Number.isNaN(birthDate.getTime()) ||
        birthDate > today ||
        values.date_of_birth < '1900-01-01'
      ) {
        setValidationError('Date of birth must be between 1900-01-01 and today.')
        return
      }
    }

    const clientPayload = {}
    const summaryPayload = {}

    for (const key of CLIENT_FIELD_KEYS) {
      if (!isEditing && key === 'status') continue
      const current = normalizeField(key, values[key])
      const previous = normalizeField(key, initial[key])
      if (isEditing ? current !== previous : current !== null) {
        clientPayload[key] = current
      }
    }

    for (const key of SUMMARY_FIELD_KEYS) {
      const current = normalizeField(key, values[key])
      const previous = normalizeField(key, initial[key])
      if (isEditing ? current !== previous : current !== null) {
        summaryPayload[key] = current
      }
    }

    onSubmit({
      clientPayload,
      summaryPayload,
      hasClientChanges: Object.keys(clientPayload).length > 0,
      hasSummaryChanges: Object.keys(summaryPayload).length > 0,
    })
  }

  return (
    <div className="client-modal-overlay">
      <button
        type="button"
        className="client-modal-backdrop"
        aria-label={`Close ${isEditing ? 'Edit' : 'Add'} Client form`}
        onClick={onClose}
        disabled={saving}
      />
      <div
        className="client-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="client-form-title"
      >
        <div className="client-modal-header">
          <h2 id="client-form-title">{isEditing ? 'Edit Client Profile' : 'Add New Client'}</h2>
          <button
            type="button"
            className="client-modal-close"
            aria-label="Close form"
            onClick={onClose}
            disabled={saving}
          >
            ×
          </button>
        </div>

        <form onSubmit={handleSubmit}>
          {(validationError || error) && (
            <p className="clients-error" role="alert" style={{ color: '#dc2626' }}>
              {validationError || error}
            </p>
          )}
          <div className="client-form-grid">
            <label>
              Full Name *
              <input
                type="text"
                name="display_name"
                maxLength={200}
                value={values.display_name}
                onChange={handleChange}
                required
              />
            </label>

            <label>
              Email
              <input type="email" name="email" value={values.email} onChange={handleChange} />
            </label>

            <label>
              Phone Number
              <input type="tel" name="phone" value={values.phone} onChange={handleChange} />
            </label>

            <label>
              Address
              <input type="text" name="address" value={values.address} onChange={handleChange} />
            </label>

            <label>
              Date of Birth
              <input
                type="date"
                name="date_of_birth"
                min="1900-01-01"
                max={new Date().toISOString().slice(0, 10)}
                value={values.date_of_birth}
                onChange={handleChange}
              />
            </label>

            <label>
              Occupation
              <input
                type="text"
                name="occupation"
                value={values.occupation}
                onChange={handleChange}
              />
            </label>

            <label className={isEditing ? undefined : 'client-form-full'}>
              Planning Stage
              <select
                name="onboarding_stage"
                value={values.onboarding_stage}
                onChange={handleChange}
              >
                <option value="">{isEditing ? 'Not provided' : 'Select current stage'}</option>
                {ONBOARDING_STAGES.map(({ value, label }) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>

            {isEditing && (
              <label>
                Status
                <select name="status" value={values.status} onChange={handleChange}>
                  {CLIENT_STATUSES.map(({ value, label }) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
            )}

            <label>
              Annual income
              <input
                type="number"
                name="annual_income"
                min="0"
                step="0.01"
                value={values.annual_income}
                onChange={handleChange}
              />
            </label>

            <label>
              Risk tolerance
              <select name="risk_tolerance" value={values.risk_tolerance} onChange={handleChange}>
                <option value="">{isEditing ? 'Not provided' : 'Select risk tolerance'}</option>
                {RISK_TOLERANCES.map(({ value, label }) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>

            <label>
              Target retirement age
              <input
                type="number"
                name="target_retirement_age"
                min="0"
                max="130"
                step="1"
                value={values.target_retirement_age}
                onChange={handleChange}
              />
            </label>
          </div>

          <div className="client-modal-actions">
            <button
              type="button"
              className="client-cancel-button"
              onClick={onClose}
              disabled={saving}
            >
              Cancel
            </button>
            <button type="submit" className="client-save-button" disabled={saving}>
              {saving ? 'Saving...' : isEditing ? 'Save Changes' : 'Save Client'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

export default ClientFormModal

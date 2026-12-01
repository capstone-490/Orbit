import { useState } from 'react'

const emptyClient = {
  name: '',
  email: '',
  phone_number: '',
  address: '',
  date_of_birth: '',
  occupation: '',
  timeline: '',
  annual_income: '',
  risk_tolerance: '',
  target_retirement_age: '',
}

const requiredFields = ['name', 'email', 'phone_number']
const numberFields = ['annual_income', 'target_retirement_age']

function initialValues(client, isEditing) {
  if (!isEditing) return { ...emptyClient }
  return Object.fromEntries(
    Object.keys(emptyClient).map((key) => [
      key,
      key === 'date_of_birth' ? '' : String(client[key] ?? ''),
    ]),
  )
}

function normalizedValue(key, value) {
  const trimmed = value.trim()
  if (!trimmed) return null
  return numberFields.includes(key) ? Number(trimmed) : trimmed
}

function ClientFormModal({ client, error, mode, onClose, onSubmit, saving }) {
  const isEditing = mode === 'edit'
  const [initial] = useState(() => initialValues(client, isEditing))
  const [values, setValues] = useState(initial)
  const [clearAge, setClearAge] = useState(false)
  const [validationError, setValidationError] = useState('')

  const handleChange = (event) => {
    const { name, value } = event.target
    setValues((current) => ({ ...current, [name]: value }))
    setValidationError('')
    if (name === 'date_of_birth' && value) setClearAge(false)
  }

  const handleSubmit = (event) => {
    event.preventDefault()

    if (requiredFields.some((key) => !values[key].trim())) {
      setValidationError('Name, email, and phone number are required.')
      return
    }

    const submittedValues = {}
    for (const [key, value] of Object.entries(values)) {
      const current = normalizedValue(key, value)
      const previous = normalizedValue(key, initial[key])
      if (isEditing ? current !== previous : current !== null) {
        submittedValues[key] = current
      }
    }
    if (clearAge) submittedValues.date_of_birth = null

    onSubmit(submittedValues)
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
              Full Name {isEditing ? '' : '*'}
              <input type="text" name="name" value={values.name} onChange={handleChange} required />
            </label>

            <label>
              Email {isEditing ? '' : '*'}
              <input
                type="email"
                name="email"
                value={values.email}
                onChange={handleChange}
                required
              />
            </label>

            <label>
              Phone Number {isEditing ? '' : '*'}
              <input
                type="tel"
                name="phone_number"
                value={values.phone_number}
                onChange={handleChange}
                required
              />
            </label>

            <label>
              Address
              <input type="text" name="address" value={values.address} onChange={handleChange} />
            </label>

            <label>
              Date of Birth (used to calculate age)
              {isEditing && (
                <span className="client-form-hint">
                  Current age: {client.age == null ? 'not provided' : `${client.age} years`}. Date
                  of birth is not stored.
                </span>
              )}
              <input
                type="date"
                name="date_of_birth"
                value={values.date_of_birth}
                max={isEditing ? new Date().toISOString().slice(0, 10) : undefined}
                onChange={handleChange}
              />
            </label>
            {isEditing && client.age != null && (
              <label>
                <input
                  type="checkbox"
                  checked={clearAge}
                  onChange={(event) => {
                    setClearAge(event.target.checked)
                    if (event.target.checked) {
                      setValues((current) => ({ ...current, date_of_birth: '' }))
                    }
                  }}
                />
                Clear stored age
              </label>
            )}

            <label>
              Occupation
              <input
                type="text"
                name="occupation"
                value={values.occupation}
                onChange={handleChange}
              />
            </label>

            <label className="client-form-full">
              Timeline
              <select name="timeline" value={values.timeline} onChange={handleChange}>
                <option value="">{isEditing ? 'Not provided' : 'Select current stage'}</option>
                <option value="Corporate Introduction">Corporate Introduction</option>
                <option value="Investment Education">Investment Education</option>
                <option value="Tax Education">Tax Education</option>
                <option value="Insurance Education">Insurance Education</option>
                <option value="Financial Needs Analysis">Financial Needs Analysis</option>
                <option value="Financial Plan">Financial Plan</option>
              </select>
            </label>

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
                <option value="Conservative">Conservative</option>
                <option value="Moderate">Moderate</option>
                <option value="Aggressive">Aggressive</option>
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

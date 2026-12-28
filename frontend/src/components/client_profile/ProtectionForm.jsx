// Substantial AI assistance used; to improve component structure, and UI styling; implementation was manually reviewed and adapted
// Below 50% AI-generated
import { useState } from 'react'
import { FiPlus, FiShield, FiTrash2, FiX } from 'react-icons/fi'
import { PROTECTION_NEED_TYPES } from '../../constants/enums'
import '../../styles/ProtectionForm.css'

function ProtectionForm({ protectionNeed = null, onClose, onSave }) {
  const isEditing = protectionNeed !== null

  const [needs, setNeeds] = useState([
    {
      key: 0,
      need_type: protectionNeed?.need_type ?? '',
      amount: protectionNeed?.amount != null ? String(protectionNeed.amount) : '',
      is_secured: protectionNeed?.is_secured ?? false,
    },
  ])

  const [nextKey, setNextKey] = useState(1)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  function updateNeed(key, field, value) {
    setNeeds((previous) =>
      previous.map((need) => (need.key === key ? { ...need, [field]: value } : need)),
    )
  }

  function addNeed() {
    setNeeds((previous) => [
      ...previous,
      {
        key: nextKey,
        need_type: '',
        amount: '',
        is_secured: false,
      },
    ])

    setNextKey((previous) => previous + 1)
  }

  function removeNeed(key) {
    setNeeds((previous) => previous.filter((need) => need.key !== key))
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')

    const payload = needs.map((need) => ({
      need_type: need.need_type,
      amount: Number(need.amount),
      is_secured: need.is_secured,
    }))

    try {
      setSaving(true)
      await onSave(isEditing ? payload[0] : payload)
      onClose()
    } catch (err) {
      setError(err.message || 'Unable to save protection needs.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="protection-form-overlay">
      <section
        className="protection-form-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="protection-form-title"
      >
        <div className="protection-form-header">
          <div className="protection-form-heading">
            <FiShield />
            <h3 id="protection-form-title">
              {isEditing ? 'Edit protection need' : 'Add protection needs'}
            </h3>
          </div>

          <button
            type="button"
            className="protection-form-close"
            onClick={onClose}
            disabled={saving}
            aria-label="Close protection form"
          >
            <FiX />
          </button>
        </div>

        <p className="protection-form-description">
          Record your client&apos;s financial protection needs.
        </p>

        <form onSubmit={handleSubmit}>
          <div className="protection-form-body">
            {needs.map((need) => (
              <div className="protection-form-item" key={need.key}>
                {!isEditing && needs.length > 1 && (
                  <button
                    type="button"
                    className="protection-form-remove"
                    onClick={() => removeNeed(need.key)}
                    disabled={saving}
                    aria-label="Remove protection need"
                  >
                    <FiTrash2 />
                  </button>
                )}

                <label className="protection-form-field">
                  Protection type
                  <select
                    value={need.need_type}
                    onChange={(event) => updateNeed(need.key, 'need_type', event.target.value)}
                    required
                    disabled={saving}
                  >
                    <option value="">Select protection type</option>

                    {PROTECTION_NEED_TYPES.map(({ value, label }) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="protection-form-field">
                  Amount ($)
                  <input
                    type="number"
                    min="0"
                    max="999999999999.99"
                    step="0.01"
                    placeholder="Enter amount"
                    value={need.amount}
                    onChange={(event) => updateNeed(need.key, 'amount', event.target.value)}
                    required
                    disabled={saving}
                  />
                </label>

                <fieldset className="protection-form-status">
                  <legend>Secured status</legend>

                  <div className="protection-form-radio-group">
                    <label>
                      <input
                        type="radio"
                        name={`secured-${need.key}`}
                        checked={need.is_secured === true}
                        onChange={() => updateNeed(need.key, 'is_secured', true)}
                        disabled={saving}
                      />
                      Secured
                    </label>

                    <label>
                      <input
                        type="radio"
                        name={`secured-${need.key}`}
                        checked={need.is_secured === false}
                        onChange={() => updateNeed(need.key, 'is_secured', false)}
                        disabled={saving}
                      />
                      Not secured
                    </label>
                  </div>
                </fieldset>
              </div>
            ))}

            {!isEditing && (
              <button
                type="button"
                className="protection-form-add"
                onClick={addNeed}
                disabled={saving}
              >
                <FiPlus />
                Add another protection need
              </button>
            )}

            {error && (
              <p className="protection-form-error" role="alert">
                {error}
              </p>
            )}
          </div>

          <div className="protection-form-footer">
            <button
              type="button"
              className="protection-form-cancel"
              onClick={onClose}
              disabled={saving}
            >
              Cancel
            </button>

            <button type="submit" className="protection-form-save" disabled={saving}>
              {saving ? 'Saving...' : isEditing ? 'Save changes' : 'Save protection needs'}
            </button>
          </div>
        </form>
      </section>
    </div>
  )
}

export default ProtectionForm

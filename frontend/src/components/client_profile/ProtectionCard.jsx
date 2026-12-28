// Substantial AI assistance used; to improve component structure, and UI styling; implementation was manually reviewed and adapted
// Below 50% AI-generated
import { useState } from 'react'
import {
  FiAlertCircle,
  FiCheckCircle,
  FiEdit2,
  FiPlus,
  FiShield,
  FiTrash2,
  FiX,
} from 'react-icons/fi'
import { PROTECTION_NEED_TYPE_LABEL } from '../../constants/enums'
import '../../styles/ProtectionCard.css'

function ProtectionCard({
  protectionNeeds = [],
  loading = false,
  error = '',
  onAddDetails,
  onEdit,
  onDelete,
}) {
  const [deletingProtection, setDeletingProtection] = useState(null)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState('')

  function formatAmount(amount) {
    return Number(amount).toLocaleString('en-CA', {
      style: 'currency',
      currency: 'CAD',
    })
  }

  function getNeedLabel(needType) {
    return PROTECTION_NEED_TYPE_LABEL[needType] ?? needType
  }

  function handleDeleteClick(protectionNeed) {
    setDeleteError('')
    setDeletingProtection(protectionNeed)
  }

  function handleCancelDelete() {
    setDeletingProtection(null)
    setDeleteError('')
  }

  async function handleConfirmDelete() {
    try {
      setDeleting(true)
      setDeleteError('')

      await onDelete(deletingProtection.id)

      setDeletingProtection(null)
    } catch (err) {
      setDeleteError(err.message || 'Unable to delete protection need.')
    } finally {
      setDeleting(false)
    }
  }

  return (
    <section className="protection-card">
      <div className="protection-header">
        <div className="protection-title">
          <FiShield />
          <h3>Protection &amp; Emergency</h3>
        </div>

        <button
          type="button"
          className="protection-add-button"
          onClick={onAddDetails}
          disabled={loading || Boolean(error)}
        >
          <FiPlus />
          Add protection
        </button>
      </div>

      {loading ? (
        <div className="protection-loading">Loading protection needs...</div>
      ) : error ? (
        <div className="protection-error" role="alert">
          {error}
        </div>
      ) : protectionNeeds.length === 0 ? (
        <div className="protection-empty-state">
          <FiShield className="protection-empty-icon" />

          <h4>No protection needs added yet</h4>

          <p>Add protection needs to help plan for your client&apos;s financial security.</p>
        </div>
      ) : (
        <div className="protection-list">
          {protectionNeeds.map((need) => {
            const label = getNeedLabel(need.need_type)

            return (
              <div className="protection-item" key={need.id}>
                <div className="protection-item-header">
                  <h4>{label}</h4>

                  <div className="protection-item-actions">
                    <button
                      type="button"
                      className="protection-edit-button"
                      onClick={() => onEdit(need)}
                      aria-label={`Edit ${label}`}
                      title="Edit protection need"
                    >
                      <FiEdit2 />
                    </button>

                    <button
                      type="button"
                      className="protection-delete-button"
                      onClick={() => handleDeleteClick(need)}
                      aria-label={`Delete ${label}`}
                      title="Delete protection need"
                    >
                      <FiTrash2 />
                    </button>
                  </div>
                </div>

                <div className="protection-item-details">
                  <span className="protection-amount">{formatAmount(need.amount)}</span>

                  <span
                    className={`protection-status ${need.is_secured ? 'secured' : 'not-secured'}`}
                  >
                    {need.is_secured ? <FiCheckCircle /> : <FiAlertCircle />}

                    {need.is_secured ? 'Secured' : 'Not secured'}
                  </span>
                </div>
              </div>
            )
          })}
        </div>
      )}

      {deletingProtection && (
        <div className="protection-delete-overlay">
          <section
            className="protection-delete-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="protection-delete-title"
          >
            <div className="protection-delete-header">
              <h3 id="protection-delete-title">Delete protection need?</h3>

              <button
                type="button"
                className="protection-delete-close"
                onClick={handleCancelDelete}
                disabled={deleting}
                aria-label="Close confirmation"
              >
                <FiX />
              </button>
            </div>

            <p>
              Are you sure you want to delete{' '}
              <strong>{getNeedLabel(deletingProtection.need_type)}</strong>? This action cannot be
              undone.
            </p>

            {deleteError && (
              <p className="protection-error" role="alert">
                {deleteError}
              </p>
            )}

            <div className="protection-delete-footer">
              <button
                type="button"
                className="protection-cancel-button"
                onClick={handleCancelDelete}
                disabled={deleting}
              >
                Cancel
              </button>

              <button
                type="button"
                className="protection-confirm-delete"
                onClick={handleConfirmDelete}
                disabled={deleting}
              >
                {deleting ? 'Deleting...' : 'Delete'}
              </button>
            </div>
          </section>
        </div>
      )}
    </section>
  )
}

export default ProtectionCard

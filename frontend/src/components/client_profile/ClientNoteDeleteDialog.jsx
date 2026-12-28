// Substantial AI assistance used.
// AI was used to assist with deletion dialog component refactoring.

function ClientNoteDeleteDialog({
  dialogRef,
  noteToDelete,
  deleting,
  deleteError,
  onClose,
  onDelete,
}) {
  return (
    <dialog
      ref={dialogRef}
      className="client-notes-modal"
      aria-labelledby="delete-note-heading"
      onCancel={(event) => {
        event.preventDefault()

        if (!deleting) onClose()
      }}
    >
      <div className="client-notes-modal-header">
        <h2 id="delete-note-heading">Delete Note</h2>

        <button
          type="button"
          className="client-notes-close"
          aria-label="Close delete dialog"
          onClick={onClose}
          disabled={deleting}
        >
          ×
        </button>
      </div>

      <p>
        Are you sure you want to delete "{noteToDelete?.title}"? This note and its version history
        will be permanently deleted. This action cannot be undone.
      </p>

      {deleteError && (
        <p className="clients-error" role="alert">
          {deleteError}
        </p>
      )}

      <div className="client-notes-modal-actions">
        <button
          type="button"
          className="client-notes-cancel-button"
          onClick={onClose}
          disabled={deleting}
        >
          Cancel
        </button>

        <button
          type="button"
          className="client-notes-confirm-delete"
          onClick={onDelete}
          disabled={deleting}
        >
          {deleting ? 'Deleting...' : 'Delete Note'}
        </button>
      </div>
    </dialog>
  )
}

export default ClientNoteDeleteDialog

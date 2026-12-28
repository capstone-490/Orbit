// Substantial AI assistance used.
// AI was used to assist with form component extraction and refactoring.

function ClientNoteFormDialog({
  dialogRef,
  client,
  editingNote,
  title,
  content,
  saving,
  formError,
  onTitleChange,
  onContentChange,
  onClose,
  onSave,
}) {
  return (
    <dialog
      ref={dialogRef}
      className="client-notes-modal"
      aria-labelledby="add-note-heading"
      onCancel={(event) => {
        if (saving) event.preventDefault()
      }}
    >
      <form onSubmit={onSave}>
        <div className="client-notes-modal-header">
          <h2 id="add-note-heading">{editingNote ? 'Edit Note' : 'Add Note'}</h2>

          <button
            type="button"
            className="client-notes-close"
            aria-label="Close dialog"
            onClick={onClose}
            disabled={saving}
          >
            ×
          </button>
        </div>

        <p>
          {editingNote
            ? `Edit an existing note for ${client.display_name}.`
            : `Add an advisor note for ${client.display_name}.`}
        </p>

        {formError && (
          <p className="clients-error" role="alert">
            {formError}
          </p>
        )}

        <label htmlFor="note-title">Title (optional)</label>

        <input
          id="note-title"
          value={title}
          onChange={(event) => onTitleChange(event.target.value)}
          placeholder="e.g. Meeting preparation"
          maxLength={250}
          disabled={saving}
        />

        <label htmlFor="note-content">Note content *</label>

        <textarea
          id="note-content"
          value={content}
          onChange={(event) => onContentChange(event.target.value)}
          placeholder="Write your note here..."
          rows={6}
          maxLength={20000}
          required
          disabled={saving}
        />

        <span className="client-notes-character-count">{content.length}/20000</span>

        <div className="client-notes-modal-actions">
          <button
            type="button"
            className="client-notes-cancel-button"
            onClick={onClose}
            disabled={saving}
          >
            Cancel
          </button>

          <button
            type="submit"
            className="client-notes-add-button"
            disabled={!content.trim() || saving}
          >
            {saving ? 'Saving...' : 'Save Note'}
          </button>
        </div>
      </form>
    </dialog>
  )
}

export default ClientNoteFormDialog

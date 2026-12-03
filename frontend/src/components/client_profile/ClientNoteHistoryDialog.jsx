// Substantial AI assistance used.
// AI was used to assist with note history component refactoring.

function ClientNoteHistoryDialog({
  dialogRef,
  selectedNote,
  history,
  historyLoading,
  historyError,
  onClose,
}) {
  return (
    <dialog
      ref={dialogRef}
      className="client-notes-modal client-note-history-modal"
      aria-labelledby="note-history-heading"
      onCancel={(event) => {
        event.preventDefault()
        onClose()
      }}
    >
      <div className="client-notes-modal-header">
        <h2 id="note-history-heading">Note History</h2>

        <button
          type="button"
          className="client-notes-close"
          aria-label="Close history dialog"
          onClick={onClose}
        >
          ×
        </button>
      </div>

      <p>Previous versions of {selectedNote?.title}.</p>

      {historyLoading ? (
        <p role="status">Loading note history...</p>
      ) : historyError ? (
        <p className="clients-error" role="alert">
          {historyError}
        </p>
      ) : history.length === 0 ? (
        <p>No previous versions available.</p>
      ) : (
        <div className="client-note-history-list">
          {history.map((version) => (
            <article className="client-note-history-card" key={version.id}>
              <div className="client-note-history-header">
                <h3>Version {version.version_number}</h3>

                <time dateTime={version.version_updated_at}>
                  {new Date(version.version_updated_at).toLocaleString()}
                </time>
              </div>

              <h4>{version.title}</h4>

              <p className="client-note-content">{version.content}</p>

              <span className="client-note-author">
                Archived: {new Date(version.archived_at).toLocaleString()}
              </span>
            </article>
          ))}
        </div>
      )}

      <div className="client-notes-modal-actions">
        <button type="button" className="client-notes-cancel-button" onClick={onClose}>
          Close
        </button>
      </div>
    </dialog>
  )
}

export default ClientNoteHistoryDialog

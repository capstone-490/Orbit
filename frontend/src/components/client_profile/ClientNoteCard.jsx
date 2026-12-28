// Substantial AI assistance used.
// AI was used to assist with component extraction and refactoring.

function ClientNoteCard({ note, onEdit, onDelete, onViewHistory }) {
  const isEdited =
    (note.version ?? 1) > 1 ||
    new Date(note.updated_at).getTime() > new Date(note.created_at).getTime()

  return (
    <article className="client-note-card">
      <div className="client-note-header">
        <div className="client-note-title-group">
          <h3>{note.title}</h3>

          {isEdited && <span className="client-note-edited">Edited</span>}
        </div>

        <div className="client-note-actions">
          <button
            type="button"
            className="client-note-action-button"
            onClick={() => onEdit(note)}
            aria-label={`Edit ${note.title}`}
          >
            Edit
          </button>

          <button
            type="button"
            className="client-note-action-button client-note-delete-button"
            onClick={() => onDelete(note)}
            aria-label={`Delete ${note.title}`}
          >
            Delete
          </button>
        </div>
      </div>

      <div className="client-note-dates">
        <span>
          Created:{' '}
          <time dateTime={note.created_at}>{new Date(note.created_at).toLocaleDateString()}</time>
        </span>

        {isEdited && (
          <span>
            Last edited:{' '}
            <time dateTime={note.updated_at}>{new Date(note.updated_at).toLocaleString()}</time>
          </span>
        )}
      </div>

      <p className="client-note-content">{note.content}</p>

      <div className="client-note-footer">
        <span className="client-note-author">
          {note.author_agent_id ? 'AI-generated note' : 'Advisor note'}
        </span>

        {isEdited && (
          <button
            type="button"
            className="client-note-action-button"
            onClick={() => onViewHistory(note)}
            aria-label={`View History for ${note.title}`}
          >
            View History
          </button>
        )}
      </div>
    </article>
  )
}

export default ClientNoteCard

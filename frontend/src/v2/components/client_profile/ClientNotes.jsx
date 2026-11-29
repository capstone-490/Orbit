import { useEffect, useState } from 'react'
import { createClientNote, deleteNote, listClientNotes, updateNote } from '../../api/notes'

function formatNoteDate(iso) {
  if (!iso) return ''
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleString([], {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  })
}

export default function ClientNotes({ clientId }) {
  const [notes, setNotes] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  // Create form
  const [newTitle, setNewTitle] = useState('')
  const [newContent, setNewContent] = useState('')
  const [creating, setCreating] = useState(false)
  const [createError, setCreateError] = useState('')

  // Inline edit state
  const [editingId, setEditingId] = useState(null)
  const [editTitle, setEditTitle] = useState('')
  const [editContent, setEditContent] = useState('')
  const [busyId, setBusyId] = useState(null)

  useEffect(() => {
    const controller = new AbortController()
    listClientNotes(clientId, { limit: 100, signal: controller.signal })
      .then((data) => {
        setNotes(data)
        setError('')
      })
      .catch((err) => {
        if (err.name === 'AbortError') return
        setError(err.message || 'Unable to load client notes.')
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [clientId])

  const handleCreate = async (event) => {
    event.preventDefault()
    setCreateError('')

    const title = newTitle.trim()
    const content = newContent.trim()
    if (!title || !content) {
      setCreateError('Both title and content are required.')
      return
    }

    setCreating(true)
    try {
      const created = await createClientNote(clientId, { title, content })
      setNotes((prev) => [created, ...prev])
      setNewTitle('')
      setNewContent('')
    } catch (err) {
      setCreateError(err.message || 'Unable to save note.')
    } finally {
      setCreating(false)
    }
  }

  const startEdit = (note) => {
    setEditingId(note.id)
    setEditTitle(note.title)
    setEditContent(note.content)
    setError('')
  }

  const handleUpdate = async (event, noteId) => {
    event.preventDefault()
    const title = editTitle.trim()
    const content = editContent.trim()
    if (!title || !content) {
      setError('Both title and content are required.')
      return
    }

    setBusyId(noteId)
    setError('')
    try {
      const updated = await updateNote(noteId, { title, content })
      setNotes((prev) => prev.map((n) => (n.id === noteId ? updated : n)))
      setEditingId(null)
    } catch (err) {
      setError(err.message || 'Unable to update note.')
    } finally {
      setBusyId(null)
    }
  }

  const handleDelete = async (noteId) => {
    setBusyId(noteId)
    setError('')
    try {
      await deleteNote(noteId)
      setNotes((prev) => prev.filter((n) => n.id !== noteId))
      if (editingId === noteId) setEditingId(null)
    } catch (err) {
      setError(err.message || 'Unable to delete note.')
    } finally {
      setBusyId(null)
    }
  }

  return (
    <section aria-labelledby="client-notes-heading">
      <h2 id="client-notes-heading">Client Notes</h2>

      <form className="client-inline-form" onSubmit={(e) => void handleCreate(e)}>
        <div className="client-form-grid">
          <label className="client-form-full">
            Note Title *
            <input
              type="text"
              required
              maxLength={250}
              placeholder="e.g. Retirement Risk Tolerance Discussion"
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
            />
          </label>
          <label className="client-form-full">
            Content *
            <textarea
              required
              maxLength={20000}
              rows={4}
              placeholder="Capture meeting takeaways, preferences, or compliance details..."
              value={newContent}
              onChange={(e) => setNewContent(e.target.value)}
            />
          </label>
        </div>

        {createError && (
          <p className="clients-error" role="alert">
            {createError}
          </p>
        )}

        <button type="submit" className="client-save-button" disabled={creating}>
          {creating ? 'Saving...' : '+ Add Note'}
        </button>
      </form>

      {error && (
        <p className="clients-error" role="alert">
          {error}
        </p>
      )}

      {loading ? (
        <p role="status">Loading notes...</p>
      ) : notes.length === 0 ? (
        <p className="client-profile-empty">No notes recorded for this client yet.</p>
      ) : (
        <ul className="client-sublist">
          {notes.map((note) => {
            const isEditing = editingId === note.id
            const isBusy = busyId === note.id

            return (
              <li key={note.id} className="client-sublist-item">
                {isEditing ? (
                  <form
                    className="client-note-edit-form"
                    onSubmit={(e) => void handleUpdate(e, note.id)}
                  >
                    <input
                      type="text"
                      required
                      maxLength={250}
                      aria-label="Edit note title"
                      value={editTitle}
                      onChange={(e) => setEditTitle(e.target.value)}
                    />
                    <textarea
                      required
                      maxLength={20000}
                      rows={4}
                      aria-label="Edit note content"
                      value={editContent}
                      onChange={(e) => setEditContent(e.target.value)}
                    />
                    <div className="client-modal-actions">
                      <button
                        type="button"
                        className="client-cancel-button"
                        disabled={isBusy}
                        onClick={() => setEditingId(null)}
                      >
                        Cancel
                      </button>
                      <button type="submit" className="client-save-button" disabled={isBusy}>
                        {isBusy ? 'Saving...' : 'Save Note'}
                      </button>
                    </div>
                  </form>
                ) : (
                  <>
                    <div>
                      <h3>{note.title}</h3>
                      <p style={{ whiteSpace: 'pre-wrap' }}>{note.content}</p>
                      <small>
                        {note.author_agent_id ? 'AI Agent' : 'Advisor'} ·{' '}
                        {formatNoteDate(note.updated_at || note.created_at)}
                      </small>
                    </div>
                    <div className="client-sublist-actions">
                      <button
                        type="button"
                        className="client-save-button"
                        disabled={isBusy}
                        onClick={() => startEdit(note)}
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        className="client-cancel-button"
                        disabled={isBusy}
                        onClick={() => void handleDelete(note.id)}
                      >
                        {isBusy ? 'Deleting...' : 'Delete'}
                      </button>
                    </div>
                  </>
                )}
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}

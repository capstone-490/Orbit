// Substantial AI assistance used.
// AI was used to assist with React component development, state management,
// note editing, version history, deletion confirmation dialogs,
// API integration, accessibility, and error handling.
// The implementation was reviewed, adapted, and manually tested by me.

import { useEffect, useRef, useState } from 'react'
import {
  createClientNote,
  deleteClientNote,
  getClientNoteHistory,
  getClientNotes,
  updateClientNote,
} from '../../services/NotesApi'
import '../../styles/ClientNotes.css'

function ClientNotes(props) {
  return <ClientNotesContent key={props.clientId} {...props} />
}

function ClientNotesContent({ client, clientId }) {
  const [notes, setNotes] = useState([])
  const [title, setTitle] = useState('')
  const [content, setContent] = useState('')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [formError, setFormError] = useState('')
  const [editingNote, setEditingNote] = useState(null)
  const [selectedNote, setSelectedNote] = useState(null)
  const [history, setHistory] = useState([])
  const [historyLoading, setHistoryLoading] = useState(false)
  const [historyError, setHistoryError] = useState('')
  const dialogRef = useRef(null)
  const requestGenerationRef = useRef(0)
  const historyDialogRef = useRef(null)
  const historyRequestRef = useRef(0)
  const [noteToDelete, setNoteToDelete] = useState(null)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState('')
  const deleteDialogRef = useRef(null)

  useEffect(() => {
    let active = true

    requestGenerationRef.current += 1

    const fetchNotes = async () => {
      try {
        const data = await getClientNotes(clientId)

        if (active) {
          setNotes(data)
        }
      } catch (fetchError) {
        if (active) {
          setError(fetchError.message)
        }
      } finally {
        if (active) {
          setLoading(false)
        }
      }
    }

    void fetchNotes()

    return () => {
      active = false
      requestGenerationRef.current += 1
    }
  }, [clientId])

  const openDialog = () => {
    setEditingNote(null)
    setTitle('')
    setContent('')
    setFormError('')
    dialogRef.current?.showModal()
  }
  const openEditDialog = (note) => {
    setEditingNote(note)
    setTitle(note.title)
    setContent(note.content)
    setFormError('')
    dialogRef.current?.showModal()
  }

  const closeDialog = () => {
    dialogRef.current?.close()
  }

  const handleSaveNote = async (event) => {
    event.preventDefault()

    if (!content.trim() || saving) return

    const requestGeneration = requestGenerationRef.current

    const payload = {
      title: title.trim() || 'Advisor Note',
      content: content.trim(),
    }

    setSaving(true)
    setFormError('')

    try {
      const savedNote = editingNote
        ? await updateClientNote(clientId, editingNote.id, payload)
        : await createClientNote(clientId, payload)

      if (requestGeneration !== requestGenerationRef.current) {
        return
      }

      if (editingNote) {
        setNotes((previousNotes) =>
          previousNotes.map((note) => (note.id === savedNote.id ? savedNote : note)),
        )
      } else {
        setNotes((previousNotes) => [savedNote, ...previousNotes])
      }

      closeDialog()
    } catch (saveError) {
      if (requestGeneration === requestGenerationRef.current) {
        setFormError(saveError.message)
      }
    } finally {
      if (requestGeneration === requestGenerationRef.current) {
        setSaving(false)
      }
    }
  }

  const openHistoryDialog = async (note) => {
    const requestGeneration = requestGenerationRef.current
    const historyRequest = ++historyRequestRef.current

    const isCurrentRequest = () =>
      requestGeneration === requestGenerationRef.current &&
      historyRequest === historyRequestRef.current

    setSelectedNote(note)
    setHistory([])
    setHistoryError('')
    setHistoryLoading(true)

    historyDialogRef.current?.showModal()

    try {
      const data = await getClientNoteHistory(clientId, note.id)

      if (isCurrentRequest()) {
        setHistory(data)
      }
    } catch (fetchError) {
      if (isCurrentRequest()) {
        setHistoryError(fetchError.message)
      }
    } finally {
      if (isCurrentRequest()) {
        setHistoryLoading(false)
      }
    }
  }

  const closeHistoryDialog = () => {
    historyRequestRef.current += 1
    historyDialogRef.current?.close()
  }

  const openDeleteDialog = (note) => {
    setNoteToDelete(note)
    setDeleteError('')
    deleteDialogRef.current?.showModal()
  }

  const closeDeleteDialog = () => {
    deleteDialogRef.current?.close()
    setNoteToDelete(null)
    setDeleteError('')
  }

  const handleDeleteNote = async () => {
    if (!noteToDelete || deleting) return

    const requestGeneration = requestGenerationRef.current
    const noteId = noteToDelete.id

    setDeleting(true)
    setDeleteError('')

    try {
      await deleteClientNote(clientId, noteId)

      if (requestGeneration !== requestGenerationRef.current) {
        return
      }

      setNotes((previousNotes) => previousNotes.filter((note) => note.id !== noteId))

      closeDeleteDialog()
    } catch (deleteRequestError) {
      if (requestGeneration === requestGenerationRef.current) {
        setDeleteError(deleteRequestError.message)
      }
    } finally {
      if (requestGeneration === requestGenerationRef.current) {
        setDeleting(false)
      }
    }
  }

  const isEdited = (note) =>
    new Date(note.updated_at).getTime() > new Date(note.created_at).getTime()

  return (
    <section className="client-notes" aria-labelledby="client-notes-heading">
      <div className="client-notes-header">
        <div>
          <h2 id="client-notes-heading">Client Notes</h2>
          <p>Manage advisor notes and meeting preparation.</p>
        </div>

        <button
          type="button"
          className="client-notes-add-button"
          onClick={openDialog}
          disabled={loading || Boolean(error)}
        >
          + Add Note
        </button>
      </div>

      {loading ? (
        <p role="status">Loading client notes...</p>
      ) : error ? (
        <p className="clients-error" role="alert">
          {error}
        </p>
      ) : notes.length === 0 ? (
        <div className="client-notes-empty">
          <h3>No notes yet</h3>
          <p>Add a note to keep track of discussions, observations and meeting preparation.</p>

          <button type="button" className="client-notes-add-button" onClick={openDialog}>
            + Add your first note
          </button>
        </div>
      ) : (
        <div className="client-notes-list">
          <p className="client-notes-count">
            {notes.length} {notes.length === 1 ? 'note' : 'notes'}
            {' · Newest first'}
          </p>

          {notes.map((note) => (
            <article className="client-note-card" key={note.id}>
              <div className="client-note-header">
                <div className="client-note-title-group">
                  <h3>{note.title}</h3>

                  {isEdited(note) && <span className="client-note-edited">Edited</span>}
                </div>

                <div className="client-note-actions">
                  <button
                    type="button"
                    className="client-note-action-button"
                    onClick={() => openEditDialog(note)}
                    aria-label={`Edit ${note.title}`}
                  >
                    Edit
                  </button>

                  <button
                    type="button"
                    className="client-note-action-button client-note-delete-button"
                    onClick={() => openDeleteDialog(note)}
                    aria-label={`Delete ${note.title}`}
                  >
                    Delete
                  </button>
                </div>
              </div>

              <div className="client-note-dates">
                <span>
                  Created:{' '}
                  <time dateTime={note.created_at}>
                    {new Date(note.created_at).toLocaleDateString()}
                  </time>
                </span>

                {isEdited(note) && (
                  <span>
                    Last edited:{' '}
                    <time dateTime={note.updated_at}>
                      {new Date(note.updated_at).toLocaleString()}
                    </time>
                  </span>
                )}
              </div>

              <p className="client-note-content">{note.content}</p>

              <div className="client-note-footer">
                <span className="client-note-author">
                  {note.author_type === 'Agent' ? 'AI-generated note' : 'Advisor note'}
                </span>

                {isEdited(note) && (
                  <button
                    type="button"
                    className="client-note-action-button"
                    onClick={() => openHistoryDialog(note)}
                    aria-label={`View History for ${note.title}`}
                  >
                    View History
                  </button>
                )}
              </div>
            </article>
          ))}
        </div>
      )}

      <dialog
        ref={dialogRef}
        className="client-notes-modal"
        aria-labelledby="add-note-heading"
        onCancel={(event) => {
          if (saving) event.preventDefault()
        }}
      >
        <form onSubmit={handleSaveNote}>
          <div className="client-notes-modal-header">
            <h2 id="add-note-heading">{editingNote ? 'Edit Note' : 'Add Note'}</h2>
            <button
              type="button"
              className="client-notes-close"
              aria-label="Close dialog"
              onClick={closeDialog}
              disabled={saving}
            >
              ×
            </button>
          </div>

          <p>
            {editingNote
              ? `Edit an existing note for ${client.name}.`
              : `Add an advisor note for ${client.name}.`}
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
            onChange={(event) => setTitle(event.target.value)}
            placeholder="e.g. Meeting preparation"
            maxLength={150}
            disabled={saving}
          />

          <label htmlFor="note-content">Note content *</label>

          <textarea
            id="note-content"
            value={content}
            onChange={(event) => setContent(event.target.value)}
            placeholder="Write your note here..."
            rows={6}
            maxLength={5000}
            required
            disabled={saving}
          />

          <span className="client-notes-character-count">{content.length}/5000</span>

          <div className="client-notes-modal-actions">
            <button
              type="button"
              className="client-notes-cancel-button"
              onClick={closeDialog}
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

      <dialog
        ref={historyDialogRef}
        className="client-notes-modal client-note-history-modal"
        aria-labelledby="note-history-heading"
        onCancel={(event) => {
          event.preventDefault()
          closeHistoryDialog()
        }}
      >
        <div className="client-notes-modal-header">
          <h2 id="note-history-heading">Note History</h2>

          <button
            type="button"
            className="client-notes-close"
            aria-label="Close history dialog"
            onClick={closeHistoryDialog}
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
          <button type="button" className="client-notes-cancel-button" onClick={closeHistoryDialog}>
            Close
          </button>
        </div>
      </dialog>
      <dialog
        ref={deleteDialogRef}
        className="client-notes-modal"
        aria-labelledby="delete-note-heading"
        onCancel={(event) => {
          event.preventDefault()

          if (!deleting) closeDeleteDialog()
        }}
      >
        <div className="client-notes-modal-header">
          <h2 id="delete-note-heading">Delete Note</h2>

          <button
            type="button"
            className="client-notes-close"
            aria-label="Close delete dialog"
            onClick={closeDeleteDialog}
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
            onClick={closeDeleteDialog}
            disabled={deleting}
          >
            Cancel
          </button>

          <button
            type="button"
            className="client-notes-confirm-delete"
            onClick={handleDeleteNote}
            disabled={deleting}
          >
            {deleting ? 'Deleting...' : 'Delete Note'}
          </button>
        </div>
      </dialog>
    </section>
  )
}

export default ClientNotes

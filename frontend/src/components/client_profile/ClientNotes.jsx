// Substantial AI assistance used.
// AI was used to assist with React component development, state management,
// note editing, version history, deletion confirmation dialogs,
// API integration, accessibility, and error handling.
// The implementation was reviewed, adapted, and manually tested by me.

import { useEffect, useRef, useState } from 'react'
import {
  createClientNote,
  deleteNote,
  listClientNotes,
  listNoteHistory,
  updateNote,
} from '../../api/notes'
import '../../styles/ClientNotes.css'
import ClientNoteCard from './ClientNoteCard'
import ClientNoteDeleteDialog from './ClientNoteDeleteDialog'
import ClientNoteFormDialog from './ClientNoteFormDialog'
import ClientNoteHistoryDialog from './ClientNoteHistoryDialog'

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
  const [noteToDelete, setNoteToDelete] = useState(null)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState('')

  const dialogRef = useRef(null)
  const historyDialogRef = useRef(null)
  const deleteDialogRef = useRef(null)
  const requestGenerationRef = useRef(0)
  const historyRequestRef = useRef(0)

  useEffect(() => {
    const controller = new AbortController()
    requestGenerationRef.current += 1

    listClientNotes(clientId, { limit: 100, signal: controller.signal })
      .then((data) => {
        setNotes(data)
        setError('')
      })
      .catch((fetchError) => {
        if (fetchError.name === 'AbortError') return
        setError(fetchError.message || 'Unable to load client notes.')
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })

    return () => {
      controller.abort()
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
        ? await updateNote(editingNote.id, payload)
        : await createClientNote(clientId, payload)

      if (requestGeneration !== requestGenerationRef.current) return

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
        setFormError(saveError.message || 'Unable to save note.')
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
      const data = await listNoteHistory(note.id)
      if (isCurrentRequest()) {
        setHistory(data)
      }
    } catch (fetchError) {
      if (isCurrentRequest()) {
        setHistoryError(fetchError.message || 'Unable to load note history.')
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
      await deleteNote(noteId)

      if (requestGeneration !== requestGenerationRef.current) return

      setNotes((previousNotes) => previousNotes.filter((note) => note.id !== noteId))
      closeDeleteDialog()
    } catch (deleteRequestError) {
      if (requestGeneration === requestGenerationRef.current) {
        setDeleteError(deleteRequestError.message || 'Unable to delete note.')
      }
    } finally {
      if (requestGeneration === requestGenerationRef.current) {
        setDeleting(false)
      }
    }
  }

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
            <ClientNoteCard
              key={note.id}
              note={note}
              onEdit={openEditDialog}
              onDelete={openDeleteDialog}
              onViewHistory={openHistoryDialog}
            />
          ))}
        </div>
      )}

      <ClientNoteFormDialog
        dialogRef={dialogRef}
        client={client}
        editingNote={editingNote}
        title={title}
        content={content}
        saving={saving}
        formError={formError}
        onTitleChange={setTitle}
        onContentChange={setContent}
        onClose={closeDialog}
        onSave={handleSaveNote}
      />

      <ClientNoteHistoryDialog
        dialogRef={historyDialogRef}
        selectedNote={selectedNote}
        history={history}
        historyLoading={historyLoading}
        historyError={historyError}
        onClose={closeHistoryDialog}
      />

      <ClientNoteDeleteDialog
        dialogRef={deleteDialogRef}
        noteToDelete={noteToDelete}
        deleting={deleting}
        deleteError={deleteError}
        onClose={closeDeleteDialog}
        onDelete={handleDeleteNote}
      />
    </section>
  )
}

export default ClientNotes

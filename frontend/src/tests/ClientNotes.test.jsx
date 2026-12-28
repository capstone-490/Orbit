// Substantial AI assistance used.
// AI was used to assist with React component testing, API mocking,
// user interaction scenarios, asynchronous state management,
// and error handling tests.
// The test cases were reviewed and adapted by me.
// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import {
  createClientNote,
  deleteNote,
  listClientNotes,
  listNoteHistory,
  updateNote,
} from '../api/notes'
import ClientNotes from '../components/client_profile/ClientNotes'

vi.mock('../api/notes', () => ({
  listClientNotes: vi.fn(),
  createClientNote: vi.fn(),
  updateNote: vi.fn(),
  listNoteHistory: vi.fn(),
  deleteNote: vi.fn(),
}))

const CLIENT_1 = '0195a1b2-c3d4-7e5f-8a9b-000000000001'
const CLIENT_2 = '0195a1b2-c3d4-7e5f-8a9b-000000000002'

const client = {
  id: CLIENT_1,
  display_name: 'Alice Smith',
}

const existingNote = {
  id: 'note-1',
  title: 'Investment discussion',
  content: 'Discussed investment goals.',
  client_id: CLIENT_1,
  version: 1,
  author_membership_id: 'mem-1',
  author_agent_id: null,
  created_at: '2026-11-27T12:00:00Z',
  updated_at: '2026-11-27T12:00:00Z',
}

const newNote = {
  id: 'note-2',
  title: 'Meeting preparation',
  content: 'Prepare questions for the next meeting.',
  client_id: CLIENT_1,
  version: 1,
  author_membership_id: 'mem-1',
  author_agent_id: null,
  created_at: '2026-11-28T12:00:00Z',
  updated_at: '2026-11-28T12:00:00Z',
}

const editedNote = {
  ...existingNote,
  title: 'Updated investment discussion',
  content: 'Discussed retirement planning.',
  version: 2,
  updated_at: '2026-11-28T14:00:00Z',
}

const firstVersion = {
  id: 'hist-1',
  note_id: existingNote.id,
  title: existingNote.title,
  content: existingNote.content,
  version_number: 1,
  edited_by_membership_id: 'mem-1',
  edited_by_agent_id: null,
  version_updated_at: existingNote.updated_at,
  archived_at: editedNote.updated_at,
}

const secondVersion = {
  ...firstVersion,
  id: 'hist-2',
  version_number: 2,
  title: 'Second investment discussion',
  content: 'Discussed additional investment options.',
  version_updated_at: '2026-11-28T13:00:00Z',
}

function renderNotes() {
  return render(<ClientNotes client={client} clientId={client.id} />)
}

async function openAddNoteDialog() {
  await waitFor(() => {
    expect(screen.getByRole('button', { name: '+ Add Note' })).toBeEnabled()
  })
  fireEvent.click(screen.getByRole('button', { name: '+ Add Note' }))
  return screen.getByRole('dialog')
}

function fillNoteForm(dialog, title, content) {
  fireEvent.change(within(dialog).getByLabelText('Title (optional)'), { target: { value: title } })
  fireEvent.change(within(dialog).getByLabelText('Note content *'), { target: { value: content } })
}

async function openEditNoteDialog(note = existingNote) {
  const button = await screen.findByRole('button', { name: `Edit ${note.title}` })
  fireEvent.click(button)
  return screen.getByRole('dialog', { name: 'Edit Note' })
}

async function openDeleteNoteDialog(note = existingNote) {
  const button = await screen.findByRole('button', { name: `Delete ${note.title}` })
  fireEvent.click(button)
  return screen.getByRole('dialog', { name: 'Delete Note' })
}

async function openNoteHistoryDialog(note = editedNote) {
  const button = await screen.findByRole('button', { name: `View History for ${note.title}` })
  await act(async () => {
    fireEvent.click(button)
  })
  return screen.getByRole('dialog', { name: 'Note History' })
}

const dialogPrototype = window.HTMLDialogElement.prototype
const originalShowModal = Object.getOwnPropertyDescriptor(dialogPrototype, 'showModal')
const originalClose = Object.getOwnPropertyDescriptor(dialogPrototype, 'close')

beforeEach(() => {
  vi.resetAllMocks()
  listClientNotes.mockResolvedValue([])
  createClientNote.mockResolvedValue(newNote)
  updateNote.mockResolvedValue(editedNote)
  listNoteHistory.mockResolvedValue([firstVersion])
  deleteNote.mockResolvedValue(null)
  Object.defineProperty(dialogPrototype, 'showModal', {
    configurable: true,
    writable: true,
    value: vi.fn(function () {
      this.setAttribute('open', '')
    }),
  })
  Object.defineProperty(dialogPrototype, 'close', {
    configurable: true,
    writable: true,
    value: vi.fn(function () {
      this.removeAttribute('open')
    }),
  })
})

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
  if (originalShowModal) {
    Object.defineProperty(dialogPrototype, 'showModal', originalShowModal)
  } else {
    delete dialogPrototype.showModal
  }
  if (originalClose) {
    Object.defineProperty(dialogPrototype, 'close', originalClose)
  } else {
    delete dialogPrototype.close
  }
})

describe('ClientNotes', () => {
  it('displays the loading state', async () => {
    let resolveNotes
    listClientNotes.mockReturnValue(
      new Promise((resolve) => {
        resolveNotes = resolve
      }),
    )
    renderNotes()
    expect(screen.getByRole('status')).toHaveTextContent('Loading client notes...')
    expect(screen.getByRole('button', { name: '+ Add Note' })).toBeDisabled()
    await act(async () => {
      resolveNotes([])
    })
    expect(screen.getByText('No notes yet')).toBeInTheDocument()
  })

  it('loads and displays existing notes', async () => {
    listClientNotes.mockResolvedValue([existingNote])
    renderNotes()
    expect(await screen.findByText(existingNote.title)).toBeInTheDocument()
    expect(screen.getByText(existingNote.content)).toBeInTheDocument()
    expect(screen.getByText('Advisor note')).toBeInTheDocument()
    expect(screen.getByText('1 note · Newest first')).toBeInTheDocument()
    expect(listClientNotes).toHaveBeenCalledWith(CLIENT_1, {
      limit: 100,
      signal: expect.any(AbortSignal),
    })
  })

  it('identifies AI-generated notes via author_agent_id', async () => {
    listClientNotes.mockResolvedValue([
      { ...existingNote, author_membership_id: null, author_agent_id: 'agent-1' },
    ])
    renderNotes()
    expect(await screen.findByText('AI-generated note')).toBeInTheDocument()
  })

  it('creates a note and displays it immediately', async () => {
    listClientNotes.mockResolvedValue([existingNote])
    renderNotes()
    const dialog = await openAddNoteDialog()
    expect(dialog).toHaveTextContent('Add an advisor note for Alice Smith.')

    fillNoteForm(dialog, newNote.title, newNote.content)
    fireEvent.click(within(dialog).getByRole('button', { name: 'Save Note' }))

    expect(await screen.findByText(newNote.title)).toBeInTheDocument()
    expect(createClientNote).toHaveBeenCalledWith(CLIENT_1, {
      title: newNote.title,
      content: newNote.content,
    })
    expect(dialog).not.toHaveAttribute('open')
    expect(screen.getAllByRole('article')).toHaveLength(2)
  })

  it('updates the character count', async () => {
    renderNotes()
    const dialog = await openAddNoteDialog()
    fireEvent.change(within(dialog).getByLabelText('Note content *'), {
      target: { value: 'Hello' },
    })
    expect(within(dialog).getByText('5/20000')).toBeInTheDocument()
  })

  it('reloads notes when the selected client changes', async () => {
    listClientNotes.mockResolvedValueOnce([existingNote])
    const { rerender } = renderNotes()
    await screen.findByText(existingNote.title)

    listClientNotes.mockResolvedValueOnce([])
    rerender(
      <ClientNotes client={{ id: CLIENT_2, display_name: 'Bob Jones' }} clientId={CLIENT_2} />,
    )
    expect(await screen.findByText('No notes yet')).toBeInTheDocument()
    expect(listClientNotes).toHaveBeenLastCalledWith(CLIENT_2, {
      limit: 100,
      signal: expect.any(AbortSignal),
    })
  })
})

describe('Editing, history, and deleting client notes', () => {
  it('updates a note without creating a duplicate', async () => {
    listClientNotes.mockResolvedValue([existingNote])
    renderNotes()
    const dialog = await openEditNoteDialog()
    fillNoteForm(dialog, editedNote.title, editedNote.content)
    fireEvent.click(within(dialog).getByRole('button', { name: 'Save Note' }))

    expect(await screen.findByText(editedNote.title)).toBeInTheDocument()
    expect(updateNote).toHaveBeenCalledWith(existingNote.id, {
      title: editedNote.title,
      content: editedNote.content,
    })
    expect(screen.getByText('Edited')).toBeInTheDocument()
    expect(dialog).not.toHaveAttribute('open')
  })

  it('opens the history dialog and displays archived versions', async () => {
    listClientNotes.mockResolvedValue([editedNote])
    listNoteHistory.mockResolvedValue([secondVersion, firstVersion])
    renderNotes()
    const dialog = await openNoteHistoryDialog()

    expect(await within(dialog).findByText('Version 2')).toBeInTheDocument()
    expect(within(dialog).getByText('Version 1')).toBeInTheDocument()
    expect(listNoteHistory).toHaveBeenCalledWith(editedNote.id)
  })

  it('deletes a note after confirmation', async () => {
    listClientNotes.mockResolvedValue([existingNote])
    renderNotes()
    const dialog = await openDeleteNoteDialog()
    fireEvent.click(within(dialog).getByRole('button', { name: 'Delete Note' }))

    await waitFor(() => {
      expect(deleteNote).toHaveBeenCalledWith(existingNote.id)
      expect(dialog).not.toHaveAttribute('open')
    })
    expect(screen.queryByText(existingNote.title)).not.toBeInTheDocument()
    expect(screen.getByText('No notes yet')).toBeInTheDocument()
  })
})

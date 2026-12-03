// Substantial AI assistance used.
// AI was used to assist with React component testing, API mocking,
// user interaction scenarios, asynchronous state management,
// and error handling tests.
// The test cases were reviewed and adapted by me.
// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import ClientNotes from '../components/client_profile/ClientNotes'
import {
  createClientNote,
  deleteClientNote,
  getClientNoteHistory,
  getClientNotes,
  updateClientNote,
} from '../services/NotesApi'

vi.mock('../services/NotesApi', () => ({
  getClientNotes: vi.fn(),
  createClientNote: vi.fn(),
  updateClientNote: vi.fn(),
  getClientNoteHistory: vi.fn(),
  deleteClientNote: vi.fn(),
}))

const client = {
  id: 1,
  name: 'Alice Smith',
}

const existingNote = {
  id: 1,
  title: 'Investment discussion',
  content: 'Discussed investment goals.',
  client_id: 1,
  author_id: 1,
  author_type: 'Advisor',
  created_at: '2026-11-27T12:00:00Z',
  updated_at: '2026-11-27T12:00:00Z',
}

const newNote = {
  id: 2,
  title: 'Meeting preparation',
  content: 'Prepare questions for the next meeting.',
  client_id: 1,
  author_id: 1,
  author_type: 'Advisor',
  created_at: '2026-11-28T12:00:00Z',
  updated_at: '2026-11-28T12:00:00Z',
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
  const button = await screen.findByRole('button', {
    name: `Edit ${note.title}`,
  })

  fireEvent.click(button)

  return screen.getByRole('dialog', {
    name: 'Edit Note',
  })
}

async function openDeleteNoteDialog(note = existingNote) {
  const button = await screen.findByRole('button', {
    name: `Delete ${note.title}`,
  })

  fireEvent.click(button)

  return screen.getByRole('dialog', {
    name: 'Delete Note',
  })
}

async function openNoteHistoryDialog(note = editedNote) {
  const button = await screen.findByRole('button', {
    name: `View History for ${note.title}`,
  })

  await act(async () => {
    fireEvent.click(button)
  })

  return screen.getByRole('dialog', {
    name: 'Note History',
  })
}

const dialogPrototype = window.HTMLDialogElement.prototype

const originalShowModal = Object.getOwnPropertyDescriptor(dialogPrototype, 'showModal')

const originalClose = Object.getOwnPropertyDescriptor(dialogPrototype, 'close')

beforeEach(() => {
  vi.resetAllMocks()

  getClientNotes.mockResolvedValue([])
  createClientNote.mockResolvedValue(newNote)
  updateClientNote.mockResolvedValue(editedNote)
  getClientNoteHistory.mockResolvedValue([firstVersion])
  deleteClientNote.mockResolvedValue(undefined)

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
  vi.unstubAllGlobals()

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

    getClientNotes.mockReturnValue(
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
    getClientNotes.mockResolvedValue([existingNote])

    renderNotes()

    expect(await screen.findByText(existingNote.title)).toBeInTheDocument()

    expect(screen.getByText(existingNote.content)).toBeInTheDocument()

    expect(screen.getByText('Advisor note')).toBeInTheDocument()
    expect(screen.getByText('1 note · Newest first')).toBeInTheDocument()

    expect(getClientNotes).toHaveBeenCalledWith(1)
  })

  it('displays multiple notes in the returned order', async () => {
    getClientNotes.mockResolvedValue([newNote, existingNote])

    renderNotes()

    await screen.findByText(newNote.title)

    const cards = screen.getAllByRole('article')

    expect(cards).toHaveLength(2)
    expect(cards[0]).toHaveTextContent(newNote.title)
    expect(cards[1]).toHaveTextContent(existingNote.title)

    expect(screen.getByText('2 notes · Newest first')).toBeInTheDocument()
  })

  it('identifies AI-generated notes', async () => {
    getClientNotes.mockResolvedValue([
      {
        ...existingNote,
        author_type: 'Agent',
      },
    ])

    renderNotes()

    expect(await screen.findByText('AI-generated note')).toBeInTheDocument()
  })

  it('displays the empty state', async () => {
    renderNotes()

    expect(await screen.findByText('No notes yet')).toBeInTheDocument()

    expect(
      screen.getByRole('button', {
        name: '+ Add your first note',
      }),
    ).toBeInTheDocument()
  })

  it('opens the Add Note dialog', async () => {
    renderNotes()

    const dialog = await openAddNoteDialog()

    expect(dialog).toHaveAttribute('open')

    expect(dialog).toHaveTextContent('Add an advisor note for Alice Smith.')
  })

  it('opens the dialog from the empty state', async () => {
    renderNotes()

    const button = await screen.findByRole('button', {
      name: '+ Add your first note',
    })

    fireEvent.click(button)

    expect(screen.getByRole('dialog')).toHaveAttribute('open')
  })

  it('closes the dialog using Cancel', async () => {
    renderNotes()

    const dialog = await openAddNoteDialog()

    fireEvent.click(within(dialog).getByRole('button', { name: 'Cancel' }))

    expect(dialog).not.toHaveAttribute('open')
  })

  it('closes the dialog using the close button', async () => {
    renderNotes()

    const dialog = await openAddNoteDialog()

    fireEvent.click(
      within(dialog).getByRole('button', {
        name: 'Close dialog',
      }),
    )

    expect(dialog).not.toHaveAttribute('open')
  })

  it('disables saving when content is empty', async () => {
    renderNotes()

    const dialog = await openAddNoteDialog()

    expect(
      within(dialog).getByRole('button', {
        name: 'Save Note',
      }),
    ).toBeDisabled()

    expect(createClientNote).not.toHaveBeenCalled()
  })

  it('disables saving when content contains only whitespace', async () => {
    renderNotes()

    const dialog = await openAddNoteDialog()

    fillNoteForm(dialog, 'Test note', '   ')

    expect(
      within(dialog).getByRole('button', {
        name: 'Save Note',
      }),
    ).toBeDisabled()

    expect(createClientNote).not.toHaveBeenCalled()
  })

  it('creates a note and displays it immediately', async () => {
    getClientNotes.mockResolvedValue([existingNote])

    renderNotes()

    const dialog = await openAddNoteDialog()

    fillNoteForm(dialog, newNote.title, newNote.content)

    fireEvent.click(
      within(dialog).getByRole('button', {
        name: 'Save Note',
      }),
    )

    expect(await screen.findByText(newNote.title)).toBeInTheDocument()

    expect(createClientNote).toHaveBeenCalledWith(1, {
      title: newNote.title,
      content: newNote.content,
    })

    expect(dialog).not.toHaveAttribute('open')

    const cards = screen.getAllByRole('article')

    expect(cards).toHaveLength(2)
    expect(cards[0]).toHaveTextContent(newNote.title)
  })

  it('uses a default title when none is provided', async () => {
    createClientNote.mockResolvedValue({
      ...newNote,
      title: 'Advisor Note',
    })

    renderNotes()

    const dialog = await openAddNoteDialog()

    fillNoteForm(dialog, '', newNote.content)

    fireEvent.click(
      within(dialog).getByRole('button', {
        name: 'Save Note',
      }),
    )

    expect(
      await screen.findByRole('heading', {
        name: 'Advisor Note',
      }),
    ).toBeInTheDocument()

    expect(createClientNote).toHaveBeenCalledWith(1, {
      title: 'Advisor Note',
      content: newNote.content,
    })
  })

  it('trims whitespace before saving a note', async () => {
    renderNotes()

    const dialog = await openAddNoteDialog()

    fillNoteForm(dialog, `  ${newNote.title}  `, `  ${newNote.content}  `)

    fireEvent.click(
      within(dialog).getByRole('button', {
        name: 'Save Note',
      }),
    )

    await screen.findByText(newNote.title)

    expect(createClientNote).toHaveBeenCalledWith(1, {
      title: newNote.title,
      content: newNote.content,
    })
  })

  it('displays an error when loading notes fails', async () => {
    getClientNotes.mockRejectedValue(new Error('Unable to load client notes.'))

    renderNotes()

    expect(await screen.findByRole('alert')).toHaveTextContent('Unable to load client notes.')

    expect(screen.getByRole('button', { name: '+ Add Note' })).toBeDisabled()
  })

  it('displays an error when saving a note fails', async () => {
    createClientNote.mockRejectedValue(new Error('Unable to create client note.'))

    renderNotes()

    const dialog = await openAddNoteDialog()

    fillNoteForm(dialog, newNote.title, newNote.content)

    fireEvent.click(
      within(dialog).getByRole('button', {
        name: 'Save Note',
      }),
    )

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'Unable to create client note.',
    )

    expect(dialog).toHaveAttribute('open')

    expect(within(dialog).getByLabelText('Note content *')).toHaveValue(newNote.content)
  })

  it('disables form controls while saving', async () => {
    let resolveSave

    createClientNote.mockReturnValue(
      new Promise((resolve) => {
        resolveSave = resolve
      }),
    )

    renderNotes()

    const dialog = await openAddNoteDialog()

    fillNoteForm(dialog, newNote.title, newNote.content)

    fireEvent.click(
      within(dialog).getByRole('button', {
        name: 'Save Note',
      }),
    )

    expect(
      within(dialog).getByRole('button', {
        name: 'Saving...',
      }),
    ).toBeDisabled()

    expect(within(dialog).getByRole('button', { name: 'Cancel' })).toBeDisabled()

    expect(within(dialog).getByLabelText('Title (optional)')).toBeDisabled()

    expect(within(dialog).getByLabelText('Note content *')).toBeDisabled()

    await act(async () => {
      resolveSave(newNote)
    })

    expect(screen.getByText(newNote.title)).toBeInTheDocument()
    expect(dialog).not.toHaveAttribute('open')
  })

  it('updates the character count', async () => {
    renderNotes()

    const dialog = await openAddNoteDialog()

    fireEvent.change(within(dialog).getByLabelText('Note content *'), {
      target: { value: 'Hello' },
    })

    expect(within(dialog).getByText('5/5000')).toBeInTheDocument()
  })

  it('resets the form when reopening the dialog', async () => {
    renderNotes()

    const dialog = await openAddNoteDialog()

    fillNoteForm(dialog, 'Unsaved title', 'Unsaved content')

    fireEvent.click(within(dialog).getByRole('button', { name: 'Cancel' }))

    await openAddNoteDialog()

    expect(within(dialog).getByLabelText('Title (optional)')).toHaveValue('')

    expect(within(dialog).getByLabelText('Note content *')).toHaveValue('')
  })

  it('reloads notes when the selected client changes', async () => {
    getClientNotes.mockResolvedValueOnce([existingNote])

    const { rerender } = renderNotes()

    await screen.findByText(existingNote.title)

    getClientNotes.mockResolvedValueOnce([])

    rerender(<ClientNotes client={{ id: 2, name: 'Bob Jones' }} clientId={2} />)

    expect(await screen.findByText('No notes yet')).toBeInTheDocument()

    expect(getClientNotes).toHaveBeenLastCalledWith(2)

    expect(screen.queryByText(existingNote.title)).not.toBeInTheDocument()
  })

  it('ignores a stale POST response when switching clients', async () => {
    let resolveSave

    createClientNote.mockReturnValueOnce(
      new Promise((resolve) => {
        resolveSave = resolve
      }),
    )

    const { rerender } = renderNotes()

    const dialog = await openAddNoteDialog()

    fillNoteForm(dialog, newNote.title, newNote.content)

    fireEvent.click(
      within(dialog).getByRole('button', {
        name: 'Save Note',
      }),
    )

    expect(createClientNote).toHaveBeenCalledWith(1, {
      title: newNote.title,
      content: newNote.content,
    })

    expect(
      within(dialog).getByRole('button', {
        name: 'Saving...',
      }),
    ).toBeDisabled()

    const secondClient = {
      id: 2,
      name: 'Bob Jones',
    }

    const secondClientNote = {
      ...existingNote,
      id: 3,
      client_id: 2,
      title: 'Bob meeting notes',
      content: 'Notes belonging to Bob.',
    }

    getClientNotes.mockResolvedValueOnce([secondClientNote])

    rerender(<ClientNotes client={secondClient} clientId={secondClient.id} />)

    await screen.findByText(secondClientNote.title)

    expect(dialog).not.toBeInTheDocument()

    await act(async () => {
      resolveSave(newNote)
    })

    expect(screen.queryByText(newNote.title)).not.toBeInTheDocument()

    expect(screen.queryByText(newNote.content)).not.toBeInTheDocument()

    expect(screen.getByText(secondClientNote.title)).toBeInTheDocument()

    expect(screen.getAllByRole('article')).toHaveLength(1)
  })

  it('ignores a stale POST error when switching clients', async () => {
    let rejectSave

    createClientNote.mockReturnValueOnce(
      new Promise((_, reject) => {
        rejectSave = reject
      }),
    )

    const { rerender } = renderNotes()

    const dialog = await openAddNoteDialog()

    fillNoteForm(dialog, newNote.title, newNote.content)

    fireEvent.click(
      within(dialog).getByRole('button', {
        name: 'Save Note',
      }),
    )

    rerender(<ClientNotes client={{ id: 2, name: 'Bob Jones' }} clientId={2} />)

    await screen.findByText('No notes yet')

    const secondDialog = await openAddNoteDialog()

    fillNoteForm(secondDialog, 'Bob note', 'Content belonging to Bob.')

    await act(async () => {
      rejectSave(new Error('Unable to create client note.'))
    })

    expect(within(secondDialog).queryByRole('alert')).not.toBeInTheDocument()

    expect(secondDialog).toHaveAttribute('open')

    expect(within(secondDialog).getByLabelText('Note content *')).toHaveValue(
      'Content belonging to Bob.',
    )

    expect(
      within(secondDialog).getByRole('button', {
        name: 'Save Note',
      }),
    ).toBeEnabled()
  })

  it('does not interrupt another client save when a stale POST resolves', async () => {
    let resolveFirstSave
    let resolveSecondSave

    createClientNote
      .mockReturnValueOnce(
        new Promise((resolve) => {
          resolveFirstSave = resolve
        }),
      )
      .mockReturnValueOnce(
        new Promise((resolve) => {
          resolveSecondSave = resolve
        }),
      )

    const { rerender } = renderNotes()

    const firstDialog = await openAddNoteDialog()

    fillNoteForm(firstDialog, newNote.title, newNote.content)

    fireEvent.click(
      within(firstDialog).getByRole('button', {
        name: 'Save Note',
      }),
    )

    rerender(<ClientNotes client={{ id: 2, name: 'Bob Jones' }} clientId={2} />)

    await screen.findByText('No notes yet')

    const secondDialog = await openAddNoteDialog()

    const secondNote = {
      ...newNote,
      id: 3,
      client_id: 2,
      title: 'Bob note',
      content: 'Content belonging to Bob.',
    }

    fillNoteForm(secondDialog, secondNote.title, secondNote.content)

    fireEvent.click(
      within(secondDialog).getByRole('button', {
        name: 'Save Note',
      }),
    )

    await act(async () => {
      resolveFirstSave(newNote)
    })

    expect(secondDialog).toHaveAttribute('open')

    expect(
      within(secondDialog).getByRole('button', {
        name: 'Saving...',
      }),
    ).toBeDisabled()

    expect(screen.queryByText(newNote.title)).not.toBeInTheDocument()

    await act(async () => {
      resolveSecondSave(secondNote)
    })

    expect(screen.getByText(secondNote.title)).toBeInTheDocument()

    expect(secondDialog).not.toHaveAttribute('open')
  })
})

describe('US 40 - Editing client notes', () => {
  it('opens the edit dialog with prefilled note fields', async () => {
    getClientNotes.mockResolvedValue([existingNote])

    renderNotes()

    const dialog = await openEditNoteDialog()

    expect(dialog).toHaveAttribute('open')

    expect(dialog).toHaveTextContent('Edit an existing note for Alice Smith.')

    expect(within(dialog).getByLabelText('Title (optional)')).toHaveValue(existingNote.title)

    expect(within(dialog).getByLabelText('Note content *')).toHaveValue(existingNote.content)
  })

  it('updates a note without creating a duplicate', async () => {
    getClientNotes.mockResolvedValue([existingNote])

    renderNotes()

    const dialog = await openEditNoteDialog()

    fillNoteForm(dialog, editedNote.title, editedNote.content)

    fireEvent.click(
      within(dialog).getByRole('button', {
        name: 'Save Note',
      }),
    )

    expect(await screen.findByText(editedNote.title)).toBeInTheDocument()

    const card = screen.getByRole('article')

    expect(within(card).getByText(editedNote.content)).toBeInTheDocument()

    expect(updateClientNote).toHaveBeenCalledWith(1, existingNote.id, {
      title: editedNote.title,
      content: editedNote.content,
    })

    expect(createClientNote).not.toHaveBeenCalled()

    expect(screen.queryByText(existingNote.title)).not.toBeInTheDocument()

    expect(screen.getAllByRole('article')).toHaveLength(1)

    expect(screen.getByText('Edited')).toBeInTheDocument()

    expect(dialog).not.toHaveAttribute('open')
  })

  it('preserves note ordering after editing an older note', async () => {
    getClientNotes.mockResolvedValue([newNote, existingNote])

    renderNotes()

    const dialog = await openEditNoteDialog()

    fillNoteForm(dialog, editedNote.title, editedNote.content)

    fireEvent.click(
      within(dialog).getByRole('button', {
        name: 'Save Note',
      }),
    )

    await screen.findByText(editedNote.title)

    const cards = screen.getAllByRole('article')

    expect(cards).toHaveLength(2)
    expect(cards[0]).toHaveTextContent(newNote.title)
    expect(cards[1]).toHaveTextContent(editedNote.title)
  })

  it('displays creation and modification dates for edited notes', async () => {
    getClientNotes.mockResolvedValue([editedNote])

    renderNotes()

    await screen.findByText(editedNote.title)

    const card = screen.getByRole('article')

    expect(within(card).getByText('Edited')).toBeInTheDocument()

    expect(card).toHaveTextContent('Created:')
    expect(card).toHaveTextContent('Last edited:')

    const dates = card.querySelectorAll('time')

    expect(dates).toHaveLength(2)

    expect(dates[0]).toHaveAttribute('datetime', editedNote.created_at)

    expect(dates[1]).toHaveAttribute('datetime', editedNote.updated_at)
  })

  it('does not display an Edited label for an unmodified note', async () => {
    getClientNotes.mockResolvedValue([existingNote])

    renderNotes()

    await screen.findByText(existingNote.title)

    expect(screen.queryByText('Edited')).not.toBeInTheDocument()

    expect(screen.queryByText('Last edited:')).not.toBeInTheDocument()

    expect(
      screen.queryByRole('button', {
        name: `View History for ${existingNote.title}`,
      }),
    ).not.toBeInTheDocument()
  })

  it('cancels editing without updating the note', async () => {
    getClientNotes.mockResolvedValue([existingNote])

    renderNotes()

    const dialog = await openEditNoteDialog()

    fillNoteForm(dialog, 'Unsaved title', 'Unsaved content')

    fireEvent.click(
      within(dialog).getByRole('button', {
        name: 'Cancel',
      }),
    )

    expect(dialog).not.toHaveAttribute('open')

    expect(updateClientNote).not.toHaveBeenCalled()

    expect(screen.getByText(existingNote.title)).toBeInTheDocument()
  })

  it('rejects empty content when editing', async () => {
    getClientNotes.mockResolvedValue([existingNote])

    renderNotes()

    const dialog = await openEditNoteDialog()

    fillNoteForm(dialog, existingNote.title, '   ')

    expect(
      within(dialog).getByRole('button', {
        name: 'Save Note',
      }),
    ).toBeDisabled()

    expect(updateClientNote).not.toHaveBeenCalled()
  })

  it('displays an error and preserves input when editing fails', async () => {
    getClientNotes.mockResolvedValue([existingNote])

    updateClientNote.mockRejectedValue(new Error('Unable to update client note.'))

    renderNotes()

    const dialog = await openEditNoteDialog()

    fillNoteForm(dialog, editedNote.title, editedNote.content)

    fireEvent.click(
      within(dialog).getByRole('button', {
        name: 'Save Note',
      }),
    )

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'Unable to update client note.',
    )

    expect(dialog).toHaveAttribute('open')

    expect(within(dialog).getByLabelText('Note content *')).toHaveValue(editedNote.content)

    expect(
      screen.getByRole('heading', {
        name: existingNote.title,
      }),
    ).toBeInTheDocument()
  })

  it('resets editing mode when opening the Add Note dialog', async () => {
    getClientNotes.mockResolvedValue([existingNote])

    renderNotes()

    const editDialog = await openEditNoteDialog()

    fireEvent.click(
      within(editDialog).getByRole('button', {
        name: 'Cancel',
      }),
    )

    const addDialog = await openAddNoteDialog()

    expect(
      within(addDialog).getByRole('heading', {
        name: 'Add Note',
      }),
    ).toBeInTheDocument()

    expect(within(addDialog).getByLabelText('Title (optional)')).toHaveValue('')

    expect(within(addDialog).getByLabelText('Note content *')).toHaveValue('')

    fillNoteForm(addDialog, newNote.title, newNote.content)

    fireEvent.click(
      within(addDialog).getByRole('button', {
        name: 'Save Note',
      }),
    )

    await screen.findByText(newNote.title)

    expect(createClientNote).toHaveBeenCalledOnce()
    expect(updateClientNote).not.toHaveBeenCalled()
  })

  it('ignores a stale PATCH response when switching clients', async () => {
    let resolveUpdate

    getClientNotes.mockResolvedValueOnce([existingNote])

    updateClientNote.mockReturnValueOnce(
      new Promise((resolve) => {
        resolveUpdate = resolve
      }),
    )

    const { rerender } = renderNotes()

    const dialog = await openEditNoteDialog()

    fillNoteForm(dialog, editedNote.title, editedNote.content)

    fireEvent.click(
      within(dialog).getByRole('button', {
        name: 'Save Note',
      }),
    )

    expect(
      within(dialog).getByRole('button', {
        name: 'Saving...',
      }),
    ).toBeDisabled()

    rerender(<ClientNotes client={{ id: 2, name: 'Bob Jones' }} clientId={2} />)

    await screen.findByText('No notes yet')

    await act(async () => {
      resolveUpdate(editedNote)
    })

    expect(dialog).not.toBeInTheDocument()

    expect(screen.queryByText(editedNote.title)).not.toBeInTheDocument()

    expect(screen.getByText('No notes yet')).toBeInTheDocument()
  })
})

describe('US 40 - Client note history', () => {
  it('opens the history dialog and displays the previous version', async () => {
    getClientNotes.mockResolvedValue([editedNote])

    renderNotes()

    const dialog = await openNoteHistoryDialog()

    expect(dialog).toHaveAttribute('open')

    expect(dialog).toHaveTextContent(`Previous versions of ${editedNote.title}.`)

    expect(await within(dialog).findByText('Version 1')).toBeInTheDocument()

    expect(within(dialog).getByText(firstVersion.title)).toBeInTheDocument()

    expect(within(dialog).getByText(firstVersion.content)).toBeInTheDocument()

    expect(getClientNoteHistory).toHaveBeenCalledWith(1, editedNote.id)
  })

  it('displays historical versions newest first', async () => {
    getClientNotes.mockResolvedValue([editedNote])

    getClientNoteHistory.mockResolvedValue([secondVersion, firstVersion])

    renderNotes()

    const dialog = await openNoteHistoryDialog()

    await within(dialog).findByText('Version 2')

    const versions = within(dialog).getAllByRole('article')

    expect(versions).toHaveLength(2)
    expect(versions[0]).toHaveTextContent('Version 2')
    expect(versions[1]).toHaveTextContent('Version 1')

    expect(versions[0]).toHaveTextContent(secondVersion.content)

    expect(versions[1]).toHaveTextContent(firstVersion.content)
  })

  it('displays historical version timestamps', async () => {
    getClientNotes.mockResolvedValue([editedNote])

    renderNotes()

    const dialog = await openNoteHistoryDialog()

    await within(dialog).findByText('Version 1')

    const version = within(dialog).getByRole('article')

    expect(version.querySelector('time')).toHaveAttribute(
      'datetime',
      firstVersion.version_updated_at,
    )

    expect(version).toHaveTextContent(
      `Archived: ${new Date(firstVersion.archived_at).toLocaleString()}`,
    )
  })

  it('displays a loading state while retrieving history', async () => {
    let resolveHistory

    getClientNotes.mockResolvedValue([editedNote])

    getClientNoteHistory.mockReturnValueOnce(
      new Promise((resolve) => {
        resolveHistory = resolve
      }),
    )

    renderNotes()

    const dialog = await openNoteHistoryDialog()

    expect(within(dialog).getByRole('status')).toHaveTextContent('Loading note history...')

    await act(async () => {
      resolveHistory([firstVersion])
    })

    expect(within(dialog).getByText('Version 1')).toBeInTheDocument()

    expect(within(dialog).queryByRole('status')).not.toBeInTheDocument()
  })

  it('displays an empty history message', async () => {
    getClientNotes.mockResolvedValue([editedNote])

    getClientNoteHistory.mockResolvedValue([])

    renderNotes()

    const dialog = await openNoteHistoryDialog()

    expect(await within(dialog).findByText('No previous versions available.')).toBeInTheDocument()
  })

  it('displays an error when retrieving history fails', async () => {
    getClientNotes.mockResolvedValue([editedNote])

    getClientNoteHistory.mockRejectedValue(new Error('Unable to load note history.'))

    renderNotes()

    const dialog = await openNoteHistoryDialog()

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'Unable to load note history.',
    )

    expect(dialog).toHaveAttribute('open')
  })

  it('closes the history dialog using the Close button', async () => {
    getClientNotes.mockResolvedValue([editedNote])

    renderNotes()

    const dialog = await openNoteHistoryDialog()

    await within(dialog).findByText('Version 1')

    fireEvent.click(
      within(dialog).getByRole('button', {
        name: 'Close',
        exact: true,
      }),
    )

    expect(dialog).not.toHaveAttribute('open')
  })

  it('closes the history dialog using the close icon', async () => {
    getClientNotes.mockResolvedValue([editedNote])

    renderNotes()

    const dialog = await openNoteHistoryDialog()

    await within(dialog).findByText('Version 1')

    fireEvent.click(
      within(dialog).getByRole('button', {
        name: 'Close history dialog',
      }),
    )

    expect(dialog).not.toHaveAttribute('open')
  })

  it('ignores an outdated history response after reopening the dialog', async () => {
    let resolveFirstHistory

    getClientNotes.mockResolvedValue([editedNote])

    getClientNoteHistory
      .mockReturnValueOnce(
        new Promise((resolve) => {
          resolveFirstHistory = resolve
        }),
      )
      .mockResolvedValueOnce([secondVersion])

    renderNotes()

    const firstDialog = await openNoteHistoryDialog()

    fireEvent.click(
      within(firstDialog).getByRole('button', {
        name: 'Close',
        exact: true,
      }),
    )

    const secondDialog = await openNoteHistoryDialog()

    await within(secondDialog).findByText('Version 2')

    await act(async () => {
      resolveFirstHistory([firstVersion])
    })

    expect(within(secondDialog).getByText('Version 2')).toBeInTheDocument()

    expect(within(secondDialog).queryByText('Version 1')).not.toBeInTheDocument()
  })

  it('ignores stale history when switching clients', async () => {
    let resolveHistory

    getClientNotes.mockResolvedValueOnce([editedNote])

    getClientNoteHistory.mockReturnValueOnce(
      new Promise((resolve) => {
        resolveHistory = resolve
      }),
    )

    const { rerender } = renderNotes()

    const dialog = await openNoteHistoryDialog()

    rerender(<ClientNotes client={{ id: 2, name: 'Bob Jones' }} clientId={2} />)

    await screen.findByText('No notes yet')

    await act(async () => {
      resolveHistory([firstVersion])
    })

    expect(dialog).not.toBeInTheDocument()

    expect(screen.queryByText(firstVersion.content)).not.toBeInTheDocument()

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })
})

const editedNote = {
  ...existingNote,
  title: 'Updated investment discussion',
  content: 'Discussed retirement planning.',
  updated_at: '2026-11-28T14:00:00Z',
}

const firstVersion = {
  id: 1,
  note_id: existingNote.id,
  title: existingNote.title,
  content: existingNote.content,
  version_number: 1,
  edited_by: 1,
  version_updated_at: existingNote.updated_at,
  archived_at: editedNote.updated_at,
}

const secondVersion = {
  ...firstVersion,
  id: 2,
  version_number: 2,
  title: 'Second investment discussion',
  content: 'Discussed additional investment options.',
  version_updated_at: '2026-11-28T13:00:00Z',
}

describe('US 40 - Dialog cancellation', () => {
  it('allows Escape cancellation when not saving', async () => {
    getClientNotes.mockResolvedValue([existingNote])

    renderNotes()

    const dialog = await openEditNoteDialog()

    const cancelEvent = new Event('cancel', {
      bubbles: true,
      cancelable: true,
    })

    fireEvent(dialog, cancelEvent)

    expect(cancelEvent.defaultPrevented).toBe(false)
    expect(updateClientNote).not.toHaveBeenCalled()
  })

  it('prevents Escape cancellation while saving', async () => {
    getClientNotes.mockResolvedValue([existingNote])

    let resolveUpdate

    updateClientNote.mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveUpdate = resolve
        }),
    )

    renderNotes()

    const dialog = await openEditNoteDialog()

    fireEvent.change(within(dialog).getByLabelText(/note content/i), {
      target: { value: editedNote.content },
    })

    fireEvent.click(
      within(dialog).getByRole('button', {
        name: 'Save Note',
      }),
    )

    await waitFor(() => {
      expect(
        within(dialog).getByRole('button', {
          name: 'Saving...',
        }),
      ).toBeDisabled()
    })

    const cancelEvent = new Event('cancel', {
      bubbles: true,
      cancelable: true,
    })

    fireEvent(dialog, cancelEvent)

    expect(cancelEvent.defaultPrevented).toBe(true)
    expect(dialog).toHaveAttribute('open')

    await act(async () => {
      resolveUpdate(editedNote)
    })

    expect(dialog).not.toHaveAttribute('open')
  })

  it('closes the history dialog when Escape is pressed', async () => {
    getClientNotes.mockResolvedValue([editedNote])
    getClientNoteHistory.mockResolvedValue([firstVersion])

    renderNotes()

    const dialog = await openNoteHistoryDialog()

    expect(dialog).toHaveAttribute('open')

    const cancelEvent = new Event('cancel', {
      bubbles: true,
      cancelable: true,
    })

    fireEvent(dialog, cancelEvent)

    expect(cancelEvent.defaultPrevented).toBe(true)
    expect(dialog).not.toHaveAttribute('open')
  })

  it('ignores a pending history response after Escape cancellation', async () => {
    getClientNotes.mockResolvedValue([editedNote])

    let resolveHistory

    getClientNoteHistory
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            resolveHistory = resolve
          }),
      )
      .mockResolvedValueOnce([secondVersion])

    renderNotes()

    const dialog = await openNoteHistoryDialog()

    fireEvent(
      dialog,
      new Event('cancel', {
        bubbles: true,
        cancelable: true,
      }),
    )

    expect(dialog).not.toHaveAttribute('open')

    const reopenedDialog = await openNoteHistoryDialog()

    expect(await within(reopenedDialog).findByText(secondVersion.content)).toBeInTheDocument()

    await act(async () => {
      resolveHistory([firstVersion])
    })

    expect(within(reopenedDialog).getByText(secondVersion.content)).toBeInTheDocument()

    expect(within(reopenedDialog).queryByText(firstVersion.content)).not.toBeInTheDocument()
  })
})
describe('US 40 - Deleting client notes', () => {
  it('opens the deletion confirmation dialog', async () => {
    getClientNotes.mockResolvedValue([existingNote])

    renderNotes()

    const dialog = await openDeleteNoteDialog()

    expect(dialog).toHaveAttribute('open')
    expect(dialog).toHaveTextContent(existingNote.title)
    expect(dialog).toHaveTextContent('permanently deleted')
    expect(deleteClientNote).not.toHaveBeenCalled()
  })

  it('cancels deletion without removing the note', async () => {
    getClientNotes.mockResolvedValue([existingNote])

    renderNotes()

    const dialog = await openDeleteNoteDialog()

    fireEvent.click(
      within(dialog).getByRole('button', {
        name: 'Cancel',
      }),
    )

    expect(dialog).not.toHaveAttribute('open')
    expect(deleteClientNote).not.toHaveBeenCalled()
    expect(screen.getByText(existingNote.title)).toBeInTheDocument()
  })

  it('deletes a note after confirmation', async () => {
    getClientNotes.mockResolvedValue([existingNote])

    renderNotes()

    const dialog = await openDeleteNoteDialog()

    fireEvent.click(
      within(dialog).getByRole('button', {
        name: 'Delete Note',
      }),
    )

    await waitFor(() => {
      expect(deleteClientNote).toHaveBeenCalledWith(1, existingNote.id)
      expect(dialog).not.toHaveAttribute('open')
    })

    expect(screen.queryByText(existingNote.title)).not.toBeInTheDocument()
    expect(screen.getByText('No notes yet')).toBeInTheDocument()
  })
})

describe('US 40 - Note deletion behavior', () => {
  it('removes only the selected note', async () => {
    getClientNotes.mockResolvedValue([newNote, existingNote])

    renderNotes()

    const dialog = await openDeleteNoteDialog(existingNote)

    fireEvent.click(
      within(dialog).getByRole('button', {
        name: 'Delete Note',
      }),
    )

    await waitFor(() => {
      expect(screen.queryByText(existingNote.title)).not.toBeInTheDocument()
    })

    expect(screen.getByText(newNote.title)).toBeInTheDocument()
    expect(screen.getAllByRole('article')).toHaveLength(1)
    expect(screen.getByText('1 note · Newest first')).toBeInTheDocument()
  })

  it('displays an error when deletion fails', async () => {
    getClientNotes.mockResolvedValue([existingNote])

    deleteClientNote.mockRejectedValue(new Error('Unable to delete client note.'))

    renderNotes()

    const dialog = await openDeleteNoteDialog()

    fireEvent.click(
      within(dialog).getByRole('button', {
        name: 'Delete Note',
      }),
    )

    expect(await within(dialog).findByText('Unable to delete client note.')).toBeInTheDocument()

    expect(dialog).toHaveAttribute('open')

    expect(
      screen.getByRole('heading', {
        name: existingNote.title,
      }),
    ).toBeInTheDocument()
  })

  it('disables controls while deleting a note', async () => {
    let resolveDelete

    getClientNotes.mockResolvedValue([existingNote])

    deleteClientNote.mockReturnValueOnce(
      new Promise((resolve) => {
        resolveDelete = resolve
      }),
    )

    renderNotes()

    const dialog = await openDeleteNoteDialog()

    fireEvent.click(
      within(dialog).getByRole('button', {
        name: 'Delete Note',
      }),
    )

    expect(
      within(dialog).getByRole('button', {
        name: 'Deleting...',
      }),
    ).toBeDisabled()

    expect(
      within(dialog).getByRole('button', {
        name: 'Cancel',
      }),
    ).toBeDisabled()

    await act(async () => {
      resolveDelete()
    })

    expect(dialog).not.toHaveAttribute('open')
    expect(screen.getByText('No notes yet')).toBeInTheDocument()
  })
})

describe('US 40 - Delete dialog cancellation', () => {
  it('closes the delete dialog when Escape is pressed', async () => {
    getClientNotes.mockResolvedValue([existingNote])

    renderNotes()

    const dialog = await openDeleteNoteDialog()

    const cancelEvent = new Event('cancel', {
      bubbles: true,
      cancelable: true,
    })

    fireEvent(dialog, cancelEvent)

    expect(cancelEvent.defaultPrevented).toBe(true)
    expect(dialog).not.toHaveAttribute('open')
    expect(deleteClientNote).not.toHaveBeenCalled()
    expect(screen.getByText(existingNote.title)).toBeInTheDocument()
  })

  it('prevents Escape cancellation while deleting', async () => {
    let resolveDelete

    getClientNotes.mockResolvedValue([existingNote])

    deleteClientNote.mockReturnValueOnce(
      new Promise((resolve) => {
        resolveDelete = resolve
      }),
    )

    renderNotes()

    const dialog = await openDeleteNoteDialog()

    fireEvent.click(
      within(dialog).getByRole('button', {
        name: 'Delete Note',
      }),
    )

    const cancelEvent = new Event('cancel', {
      bubbles: true,
      cancelable: true,
    })

    fireEvent(dialog, cancelEvent)

    expect(cancelEvent.defaultPrevented).toBe(true)
    expect(dialog).toHaveAttribute('open')

    await act(async () => {
      resolveDelete()
    })

    expect(dialog).not.toHaveAttribute('open')
    expect(screen.getByText('No notes yet')).toBeInTheDocument()
  })
})

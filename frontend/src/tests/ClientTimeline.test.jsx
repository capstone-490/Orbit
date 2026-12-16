// 50% or more AI-generated code
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import { getClientTimeline, updateClient } from '../api/clients'
import { createClientNote } from '../api/notes'
import ClientTimeline from '../components/client_profile/ClientTimeline'

vi.mock('../api/clients', () => ({
  getClientTimeline: vi.fn(),
  updateClient: vi.fn(),
}))

vi.mock('../api/notes', () => ({
  createClientNote: vi.fn(),
}))

const CLIENT_ID = '0195a1b2-c3d4-7e5f-8a9b-000000000001'
const client = { id: CLIENT_ID, display_name: 'Alice Smith', onboarding_stage: null }

const ITEMS = [
  {
    id: 'f1',
    kind: 'follow_up',
    title: 'Call back re: plan',
    status: 'todo',
    summary: null,
    occurred_at: '2026-11-05T12:00:00Z',
  },
  {
    id: 'n1',
    kind: 'note',
    title: 'KYC note',
    status: 'advisor',
    summary: 'Moderate risk',
    occurred_at: '2026-11-04T12:00:00Z',
  },
  {
    id: 't1',
    kind: 'task',
    title: 'Collect statements',
    status: 'todo',
    summary: null,
    occurred_at: '2026-11-03T12:00:00Z',
  },
  {
    id: 'm1',
    kind: 'meeting',
    title: 'Intro meeting',
    status: 'completed',
    summary: null,
    occurred_at: '2026-11-02T12:00:00Z',
  },
]

const dialogPrototype = window.HTMLDialogElement.prototype
const originalShowModal = Object.getOwnPropertyDescriptor(dialogPrototype, 'showModal')
const originalClose = Object.getOwnPropertyDescriptor(dialogPrototype, 'close')

const renderTimeline = () =>
  render(<ClientTimeline client={client} clientId={CLIENT_ID} onClientUpdated={vi.fn()} />)

const listTitles = () =>
  within(screen.getByRole('list', { name: 'Client timeline' }))
    .getAllByRole('listitem')
    .map((li) => li.textContent)

describe('ClientTimeline', () => {
  beforeEach(() => {
    getClientTimeline.mockResolvedValue(ITEMS)
    updateClient.mockResolvedValue(client)
    createClientNote.mockResolvedValue({ id: 'n2', title: 'Demo note', content: 'Hello' })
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
    vi.clearAllMocks()
    if (originalShowModal) Object.defineProperty(dialogPrototype, 'showModal', originalShowModal)
    else delete dialogPrototype.showModal
    if (originalClose) Object.defineProperty(dialogPrototype, 'close', originalClose)
    else delete dialogPrototype.close
  })

  it('loads the timeline once and renders items in server order', async () => {
    renderTimeline()

    await screen.findByText('Call back re: plan')
    expect(getClientTimeline).toHaveBeenCalledTimes(1)
    expect(getClientTimeline).toHaveBeenCalledWith(
      CLIENT_ID,
      expect.objectContaining({ type: 'all' }),
    )
    const rows = listTitles()
    expect(rows[0]).toContain('Call back re: plan')
    expect(rows[1]).toContain('KYC note')
    expect(rows[2]).toContain('Collect statements')
    expect(rows[3]).toContain('Intro meeting')
  })

  it('shows a labelled icon for each kind', async () => {
    renderTimeline()

    await screen.findByText('Intro meeting')
    expect(screen.getByRole('img', { name: 'Meeting' })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'Note' })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'Follow-Up' })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'Task' })).toBeInTheDocument()
  })

  it('shows status badges', async () => {
    renderTimeline()

    await screen.findByText('Intro meeting')
    expect(screen.getAllByText('Pending')).toHaveLength(2)
    expect(screen.getByText('Advisor Note')).toBeInTheDocument()
    expect(screen.getByText('Completed')).toBeInTheDocument()
  })

  it('refetches with the chosen filter chip', async () => {
    renderTimeline()
    await screen.findByText('Intro meeting')

    getClientTimeline.mockResolvedValueOnce([ITEMS[3]])
    fireEvent.click(screen.getByRole('button', { name: 'Meetings' }))

    await waitFor(() =>
      expect(getClientTimeline).toHaveBeenLastCalledWith(
        CLIENT_ID,
        expect.objectContaining({ type: 'meetings' }),
      ),
    )
    expect(screen.getByRole('button', { name: 'Meetings' })).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByRole('button', { name: 'All' })).toHaveAttribute('aria-pressed', 'false')
    await waitFor(() => expect(screen.queryByText('KYC note')).not.toBeInTheDocument())
    expect(screen.getByText('Intro meeting')).toBeInTheDocument()
  })

  it('uses the notes filter for the Notes & Follow-Ups chip', async () => {
    renderTimeline()
    await screen.findByText('Intro meeting')

    fireEvent.click(screen.getByRole('button', { name: 'Notes & Follow-Ups' }))

    await waitFor(() =>
      expect(getClientTimeline).toHaveBeenLastCalledWith(
        CLIENT_ID,
        expect.objectContaining({ type: 'notes' }),
      ),
    )
  })

  it('filters by search text on title and summary', async () => {
    renderTimeline()
    await screen.findByText('Intro meeting')

    fireEvent.change(screen.getByLabelText('Search timeline'), { target: { value: 'risk' } })

    expect(screen.getByText('KYC note')).toBeInTheDocument() // matched via summary
    expect(screen.queryByText('Intro meeting')).not.toBeInTheDocument()
    expect(getClientTimeline).toHaveBeenCalledTimes(1) // search does not refetch
  })

  it('shows a no-match message for search', async () => {
    renderTimeline()
    await screen.findByText('Intro meeting')

    fireEvent.change(screen.getByLabelText('Search timeline'), { target: { value: 'zzz' } })

    expect(screen.getByText('No activity matches "zzz".')).toBeInTheDocument()
  })

  it('shows the empty state for a client with no history', async () => {
    getClientTimeline.mockResolvedValueOnce([])
    renderTimeline()

    expect(
      await screen.findByText('No meetings, tasks, or notes recorded yet.'),
    ).toBeInTheDocument()
  })

  it('shows an error when the request fails', async () => {
    getClientTimeline.mockRejectedValueOnce(new Error('Client not found.'))
    renderTimeline()

    expect(await screen.findByRole('alert')).toHaveTextContent('Client not found.')
  })

  it('clears old items when a refetch fails', async () => {
    renderTimeline()
    await screen.findByText('Intro meeting')

    getClientTimeline.mockRejectedValueOnce(new Error('Server error'))
    fireEvent.click(screen.getByRole('button', { name: 'Tasks' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Server error')
    expect(screen.queryByText('KYC note')).not.toBeInTheDocument()
    expect(screen.queryByText('Intro meeting')).not.toBeInTheDocument()
    expect(
      screen.queryByText('No meetings, tasks, or notes recorded yet.'),
    ).not.toBeInTheDocument()
  })

  it('adds a note and refetches so it appears at the top', async () => {
    renderTimeline()
    await screen.findByText('Intro meeting')

    const newItem = {
      id: 'n2',
      kind: 'note',
      title: 'Demo note',
      status: 'advisor',
      summary: 'Hello',
      occurred_at: '2026-11-06T12:00:00Z',
    }
    getClientTimeline.mockResolvedValueOnce([newItem, ...ITEMS])

    fireEvent.click(screen.getByRole('button', { name: /add note/i }))
    fireEvent.change(screen.getByLabelText('Note content *'), { target: { value: 'Hello' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save Note' }))

    await waitFor(() =>
      expect(createClientNote).toHaveBeenCalledWith(CLIENT_ID, {
        title: 'Advisor Note',
        content: 'Hello',
      }),
    )
    await waitFor(() => expect(getClientTimeline).toHaveBeenCalledTimes(2))
    await screen.findByText('Demo note')
    expect(listTitles()[0]).toContain('Demo note')
  })

  it('keeps a stage-update error when the timeline refetches', async () => {
    renderTimeline()
    await screen.findByText('Intro meeting')

    updateClient.mockRejectedValueOnce(new Error('Stage update failed'))
    fireEvent.change(screen.getByLabelText('Client planning stage'), {
      target: { value: 'investment_education' },
    })
    expect(await screen.findByRole('alert')).toHaveTextContent('Stage update failed')

    fireEvent.click(screen.getByRole('button', { name: 'Meetings' }))
    await waitFor(() =>
      expect(getClientTimeline).toHaveBeenLastCalledWith(
        CLIENT_ID,
        expect.objectContaining({ type: 'meetings' }),
      ),
    )
    await screen.findByText('Intro meeting')
    expect(screen.getByRole('alert')).toHaveTextContent('Stage update failed')
  })
})

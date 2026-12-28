// @vitest-environment jsdom
// Substantial AI assistance used; verified with frontend tests.
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useParams } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import { API_BASE_URL } from '../api/client'
import Clients from '../pages/Clients'

const ALICE_ID = '0195a1b2-c3d4-7e5f-8a9b-000000000001'
const BOB_ID = '0195a1b2-c3d4-7e5f-8a9b-000000000002'
const CHARLIE_ID = '0195a1b2-c3d4-7e5f-8a9b-000000000003'

const alice = {
  id: ALICE_ID,
  display_name: 'Alice Smith',
  email: 'alice@example.com',
  phone: '514-555-1111',
}

const bob = {
  id: BOB_ID,
  display_name: 'Bob Jones',
  email: 'bob@example.com',
  phone: '514-555-2222',
}

const response = (body, ok = true, status = ok ? 200 : 400) => ({
  ok,
  status,
  json: vi.fn().mockResolvedValue(body),
})

function mockInitialClients(clients = [alice, bob]) {
  fetch.mockResolvedValueOnce(response(clients))
}

function openForm() {
  fireEvent.click(screen.getByRole('button', { name: /add client/i }))
  return screen.getByRole('dialog', { name: /add new client/i })
}

function renderClients() {
  return render(
    <MemoryRouter>
      <Clients />
    </MemoryRouter>,
  )
}

function ClientRoute() {
  const { clientId } = useParams()
  return <p>Client profile {clientId}</p>
}

function fillClientFields(dialog) {
  fireEvent.change(within(dialog).getByLabelText(/full name/i), {
    target: { value: 'Charlie Brown' },
  })
  fireEvent.change(within(dialog).getByLabelText(/email/i), {
    target: { value: 'charlie@example.com' },
  })
  fireEvent.change(within(dialog).getByLabelText(/phone number/i), {
    target: { value: '514-555-3333' },
  })
}

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn())
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

describe('US-14: Client directory', () => {
  it('loads and displays client names and emails', async () => {
    mockInitialClients()
    renderClients()

    expect(screen.getAllByText('Loading clients...').length).toBeGreaterThan(0)
    expect(await screen.findByText('Alice Smith')).toBeInTheDocument()
    expect(screen.getByText('alice@example.com')).toBeInTheDocument()
    expect(screen.getByText('Bob Jones')).toBeInTheDocument()
    expect(screen.getByText('All Clients (2)')).toBeInTheDocument()
    expect(fetch).toHaveBeenCalledWith(
      `${API_BASE_URL}/clients?limit=200&offset=0`,
      expect.objectContaining({ method: 'GET', credentials: 'include' }),
    )
  })

  it('shows an empty state when there are no clients', async () => {
    mockInitialClients([])
    renderClients()
    expect(await screen.findByText('No clients found.')).toBeInTheDocument()
  })

  it('shows an error when the API fails', async () => {
    fetch.mockResolvedValueOnce(response({ detail: 'Failed to load clients.' }, false, 500))
    renderClients()
    expect(await screen.findByRole('alert')).toHaveTextContent('Failed to load clients.')
    expect(screen.getByText('Unable to display clients.')).toBeInTheDocument()
  })

  it('links each client arrow to that client profile', async () => {
    mockInitialClients()
    render(
      <MemoryRouter initialEntries={['/clients']}>
        <Routes>
          <Route path="/clients" element={<Clients />} />
          <Route path="/clients/:clientId" element={<ClientRoute />} />
        </Routes>
      </MemoryRouter>,
    )
    await screen.findByText('Alice Smith')
    fireEvent.click(screen.getByRole('link', { name: 'View Alice Smith information' }))
    expect(await screen.findByText(`Client profile ${ALICE_ID}`)).toBeInTheDocument()
  })
})

describe('US-15: Search clients', () => {
  it('filters by name, ignoring case', async () => {
    mockInitialClients()
    renderClients()
    await screen.findByText('Alice Smith')
    fireEvent.change(screen.getByRole('searchbox', { name: /search clients/i }), {
      target: { value: 'ALICE' },
    })
    expect(screen.getByText('Alice Smith')).toBeInTheDocument()
    expect(screen.queryByText('Bob Jones')).not.toBeInTheDocument()
  })

  it('filters by email', async () => {
    mockInitialClients()
    renderClients()
    await screen.findByText('Alice Smith')
    fireEvent.change(screen.getByRole('searchbox', { name: /search clients/i }), {
      target: { value: 'bob@example.com' },
    })
    expect(screen.getByText('Bob Jones')).toBeInTheDocument()
    expect(screen.queryByText('Alice Smith')).not.toBeInTheDocument()
  })

  it('shows no matches and restores clients when search is cleared', async () => {
    mockInitialClients()
    renderClients()
    await screen.findByText('Alice Smith')
    const search = screen.getByRole('searchbox', { name: /search clients/i })
    fireEvent.change(search, { target: { value: 'nobody' } })
    expect(screen.getByText('No clients found.')).toBeInTheDocument()
    fireEvent.change(search, { target: { value: '' } })
    expect(screen.getByText('Alice Smith')).toBeInTheDocument()
    expect(screen.getByText('Bob Jones')).toBeInTheDocument()
  })
})

describe('US-16: Add client', () => {
  it('opens and closes the form', async () => {
    mockInitialClients([])
    renderClients()
    await screen.findByText('No clients found.')
    openForm()
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('requires full name before submission', async () => {
    mockInitialClients([])
    renderClients()
    await screen.findByText('No clients found.')
    const dialog = openForm()
    expect(within(dialog).getByLabelText(/full name/i)).toBeRequired()
    fireEvent.click(within(dialog).getByRole('button', { name: /save client/i }))
    expect(fetch).toHaveBeenCalledTimes(1)
  })

  it('creates a client and refreshes the directory', async () => {
    mockInitialClients([])
    const created = {
      id: CHARLIE_ID,
      display_name: 'Charlie Brown',
      email: 'charlie@example.com',
      phone: '514-555-3333',
    }
    fetch.mockResolvedValueOnce(response(created, true, 201))
    fetch.mockResolvedValueOnce(response([created]))

    renderClients()
    await screen.findByText('No clients found.')
    const dialog = openForm()
    fillClientFields(dialog)
    fireEvent.click(within(dialog).getByRole('button', { name: /save client/i }))

    expect(await screen.findByText('Charlie Brown')).toBeInTheDocument()
    expect(screen.getByText('Client "Charlie Brown" saved successfully.')).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()

    const [, options] = fetch.mock.calls[1]
    expect(options.method).toBe('POST')
    expect(JSON.parse(options.body)).toEqual({
      display_name: 'Charlie Brown',
      email: 'charlie@example.com',
      phone: '514-555-3333',
    })
    expect(fetch).toHaveBeenCalledTimes(3)
  })

  it('displays duplicate-client errors', async () => {
    mockInitialClients([])
    fetch.mockResolvedValueOnce(
      response({ detail: 'An active client with this email already exists.' }, false, 409),
    )
    renderClients()
    await screen.findByText('No clients found.')
    const dialog = openForm()
    fillClientFields(dialog)
    fireEvent.click(within(dialog).getByRole('button', { name: /save client/i }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('already exists')
    expect(screen.getByRole('dialog')).toBeInTheDocument()
  })

  it('displays a network error when saving fails', async () => {
    mockInitialClients([])
    fetch.mockRejectedValueOnce(new Error('Network unavailable'))
    renderClients()
    await screen.findByText('No clients found.')
    const dialog = openForm()
    fillClientFields(dialog)
    fireEvent.click(within(dialog).getByRole('button', { name: /save client/i }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Network unavailable')
  })

  it('rejects invalid phone numbers before sending a request', async () => {
    mockInitialClients([])
    renderClients()
    await screen.findByText('No clients found.')
    const dialog = openForm()
    fillClientFields(dialog)
    fireEvent.change(within(dialog).getByLabelText(/phone number/i), {
      target: { value: '12345' },
    })
    fireEvent.click(within(dialog).getByRole('button', { name: /save client/i }))
    expect(
      within(dialog).getByText(/please enter a valid 10-digit canadian or us phone number/i),
    ).toBeInTheDocument()
    expect(fetch).toHaveBeenCalledTimes(1)
  })
})

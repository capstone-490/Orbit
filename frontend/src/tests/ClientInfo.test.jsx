// @vitest-environment jsdom
// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import { getClientPresentations, updateClientPresentationStatus } from '../api/client_presentations'
import { getClient, getClientTimeline, updateClient } from '../api/clients'
import {
  createFinancialSnapshot,
  getActionableIssues,
  getFinancialSummary,
  getLatestFinancialSnapshot,
  upsertFinancialSummary,
} from '../api/financials'
import { listClientGoals, listGoalTypes } from '../api/goals'
import { listMeetings } from '../api/meetings'
import { listClientNotes } from '../api/notes'
import { listProtectionNeeds } from '../api/protectionNeeds'
import { listTasks } from '../api/tasks'
import ClientInfo from '../pages/ClientInfo'

vi.mock('../api/client_presentations', () => ({
  getClientPresentations: vi.fn(),
  updateClientPresentationStatus: vi.fn(),
}))
vi.mock('../api/clients', () => ({
  getClient: vi.fn(),
  updateClient: vi.fn(),
  deleteClient: vi.fn(),
  getClientTimeline: vi.fn(),
}))
vi.mock('../api/financials', () => ({
  getFinancialSummary: vi.fn(),
  upsertFinancialSummary: vi.fn(),
  getLatestFinancialSnapshot: vi.fn(),
  createFinancialSnapshot: vi.fn(),
  replaceFinancialSnapshot: vi.fn(),
  finalizeFinancialSnapshot: vi.fn(),
  getActionableIssues: vi.fn(),
}))
vi.mock('../api/goals', () => ({
  listClientGoals: vi.fn(),
  listGoalTypes: vi.fn(),
  createClientGoals: vi.fn(),
  deleteClientGoal: vi.fn(),
}))
vi.mock('../api/protectionNeeds', () => ({
  listProtectionNeeds: vi.fn(),
  createProtectionNeeds: vi.fn(),
  updateProtectionNeed: vi.fn(),
  deleteProtectionNeed: vi.fn(),
}))
vi.mock('../api/meetings', () => ({
  listMeetings: vi.fn(),
  createMeeting: vi.fn(),
  updateMeetingStatus: vi.fn(),
}))
vi.mock('../api/tasks', () => ({
  listTasks: vi.fn(),
  createTask: vi.fn(),
  updateTask: vi.fn(),
  deleteTask: vi.fn(),
}))
vi.mock('../api/notes', () => ({
  listClientNotes: vi.fn(),
  createClientNote: vi.fn(),
  updateNote: vi.fn(),
  deleteNote: vi.fn(),
  listNoteHistory: vi.fn(),
}))

const CLIENT_ID = '0195a1b2-c3d4-7e5f-8a9b-000000000001'

const client = {
  id: CLIENT_ID,
  display_name: 'Alice Smith',
  email: 'alice@example.com',
  phone: '514-555-1111',
  address: '100 Example Avenue',
  date_of_birth: '1984-05-10',
  age: 42,
  occupation: 'Teacher',
  onboarding_stage: 'financial_needs_analysis',
  status: 'active',
  last_contacted_at: null,
}

function renderClientInfo(path = `/clients/${CLIENT_ID}`) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/clients/:clientId" element={<ClientInfo />} />
      </Routes>
    </MemoryRouter>,
  )
}

beforeEach(() => {
  vi.clearAllMocks()
  getClient.mockResolvedValue(client)
  getFinancialSummary.mockResolvedValue(null)
  getLatestFinancialSnapshot.mockResolvedValue(null)
  getActionableIssues.mockResolvedValue([])
  listClientGoals.mockResolvedValue([])
  listGoalTypes.mockResolvedValue([])
  listProtectionNeeds.mockResolvedValue([])
  listMeetings.mockResolvedValue([])
  listTasks.mockResolvedValue([])
  listClientNotes.mockResolvedValue([])
  getClientPresentations.mockResolvedValue([])
  getClientTimeline.mockResolvedValue([])
  updateClientPresentationStatus.mockResolvedValue({
    status: 'completed',
    completed_at: '2026-12-05T01:00:00+00:00',
  })
})

afterEach(() => {
  cleanup()
})

describe('Client information page', () => {
  it('loads the selected client profile', async () => {
    renderClientInfo()

    expect(await screen.findByRole('heading', { name: 'Alice Smith' })).toBeInTheDocument()
    expect(screen.getByText('alice@example.com')).toBeInTheDocument()
    expect(screen.getByText('514-555-1111')).toBeInTheDocument()
    expect(screen.getByText('100 Example Avenue')).toBeInTheDocument()
    expect(screen.getByText(/42 years/)).toBeInTheDocument()
    expect(screen.getByText('Teacher')).toBeInTheDocument()
    expect(screen.getByText('Financial Needs Analysis')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /back to clients/i })).toHaveAttribute(
      'href',
      '/clients',
    )
    expect(getClient).toHaveBeenCalledWith(CLIENT_ID, { signal: expect.any(AbortSignal) })
  })

  it('rejects non-UUID route params without hitting the API', () => {
    renderClientInfo('/clients/999')
    expect(screen.getByRole('alert')).toHaveTextContent('Client not found.')
    expect(getClient).not.toHaveBeenCalled()
  })

  it('shows an explicit message when the client does not exist', async () => {
    const err = new Error('Client not found.')
    err.status = 404
    getClient.mockRejectedValueOnce(err)
    renderClientInfo()
    expect(await screen.findByRole('alert')).toHaveTextContent('Client not found.')
    expect(screen.getByRole('link', { name: /back to clients/i })).toBeInTheDocument()
  })

  it('shows the request error when fetching the client rejects', async () => {
    getClient.mockRejectedValueOnce(new Error('Network unavailable'))
    renderClientInfo()
    expect(await screen.findByRole('alert')).toHaveTextContent('Network unavailable')
  })

  it('switches between client profile sections from the menu bar', async () => {
    renderClientInfo()
    await screen.findByRole('heading', { name: 'Alice Smith' })

    expect(screen.getByRole('tab', { name: 'Overview' })).toHaveAttribute('aria-selected', 'true')

    fireEvent.click(screen.getByRole('tab', { name: 'Timeline' }))
    expect(screen.getByRole('tab', { name: 'Timeline' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('tabpanel')).toHaveTextContent(
      'Current stage: Financial Needs Analysis',
    )

    fireEvent.click(screen.getByRole('tab', { name: 'Documents' }))
    expect(
      await within(screen.getByRole('tabpanel')).findByRole('heading', {
        name: 'Stage presentations',
      }),
    ).toBeInTheDocument()

    fireEvent.click(screen.getByRole('tab', { name: 'Tasks' }))
    expect(screen.getByRole('tabpanel')).toHaveTextContent('Client Tasks & Follow-Ups')
    expect(await screen.findByText('No tasks assigned to this client yet.')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('tab', { name: 'Meetings' }))
    expect(
      await within(screen.getByRole('tabpanel')).findByRole('heading', { name: 'Client Meetings' }),
    ).toBeInTheDocument()
    expect(listMeetings).toHaveBeenCalledWith(
      expect.objectContaining({ client_id: CLIENT_ID, limit: 100 }),
    )
  })

  it('supports arrow, Home, and End keyboard navigation between sections', async () => {
    renderClientInfo()
    await screen.findByRole('heading', { name: 'Alice Smith' })

    const overviewTab = screen.getByRole('tab', { name: 'Overview' })
    fireEvent.keyDown(overviewTab, { key: 'ArrowRight' })
    expect(screen.getByRole('tab', { name: 'Timeline' })).toHaveAttribute('aria-selected', 'true')

    fireEvent.keyDown(screen.getByRole('tab', { name: 'Timeline' }), { key: 'ArrowLeft' })
    expect(screen.getByRole('tab', { name: 'Overview' })).toHaveAttribute('aria-selected', 'true')

    fireEvent.keyDown(overviewTab, { key: 'End' })
    expect(screen.getByRole('tab', { name: 'Documents' })).toHaveAttribute('aria-selected', 'true')

    fireEvent.keyDown(screen.getByRole('tab', { name: 'Documents' }), { key: 'Home' })
    expect(screen.getByRole('tab', { name: 'Overview' })).toHaveAttribute('aria-selected', 'true')
    expect(await screen.findByText('No actionable issues available yet')).toBeInTheDocument()
  })

  it('opens the Notes tab and loads client notes', async () => {
    renderClientInfo()
    await screen.findByRole('heading', { name: 'Alice Smith' })

    fireEvent.click(screen.getByRole('tab', { name: 'Notes' }))
    expect(screen.getByRole('tab', { name: 'Notes' })).toHaveAttribute('aria-selected', 'true')
    expect(await screen.findByText('No notes yet')).toBeInTheDocument()
    expect(listClientNotes).toHaveBeenCalledWith(CLIENT_ID, expect.objectContaining({ limit: 100 }))
  })

  it('loads and saves recurring expenses in the financial snapshot tab', async () => {
    createFinancialSnapshot.mockResolvedValueOnce({
      snapshot: { id: 'snap-1', version_number: 1, as_of_date: '2026-12-08', status: 'draft' },
      expenses: [{ id: 'exp-1', description: 'Utilities', amount: '100.00', frequency: 'monthly' }],
      incomes: [],
      assets: [],
      debts: [],
    })

    renderClientInfo()
    await screen.findByRole('heading', { name: 'Alice Smith' })

    fireEvent.click(screen.getByRole('tab', { name: 'Financial Snapshot' }))
    expect(await screen.findByText('No expenses added yet.')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Add expense' }))
    fireEvent.change(screen.getByLabelText('Expense description'), {
      target: { value: 'Utilities' },
    })
    fireEvent.change(screen.getByLabelText('Expense amount'), { target: { value: '100' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save snapshot' }))

    expect(await screen.findByText('Financial snapshot saved.')).toBeInTheDocument()
    expect(createFinancialSnapshot).toHaveBeenCalledWith(CLIENT_ID, {
      expenses: [{ description: 'Utilities', amount: 100, frequency: 'monthly' }],
      incomes: [],
      assets: [],
      debts: [],
    })
  })

  it('patches changed profile fields and updates financial summary separately', async () => {
    updateClient.mockResolvedValueOnce({ ...client, occupation: 'Principal' })
    upsertFinancialSummary.mockResolvedValueOnce({
      annual_income: '95000.00',
      risk_tolerance: 'moderate',
      target_retirement_age: 65,
    })

    renderClientInfo()
    await screen.findByRole('heading', { name: 'Alice Smith' })

    fireEvent.click(screen.getByRole('button', { name: 'Edit profile' }))
    fireEvent.change(screen.getByLabelText('Occupation'), { target: { value: 'Principal' } })
    fireEvent.change(screen.getByLabelText('Annual income'), { target: { value: '95000' } })
    fireEvent.change(screen.getByLabelText('Risk tolerance'), { target: { value: 'moderate' } })
    fireEvent.change(screen.getByLabelText('Target retirement age'), { target: { value: '65' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }))

    expect(await screen.findByText('Client profile updated successfully.')).toBeInTheDocument()
    expect(screen.getByText('Principal')).toBeInTheDocument()
    expect(screen.getByText('$95,000.00')).toBeInTheDocument()
    expect(screen.getByText('Moderate')).toBeInTheDocument()
    expect(screen.getByText('65 years')).toBeInTheDocument()

    expect(updateClient).toHaveBeenCalledWith(CLIENT_ID, { occupation: 'Principal' })
    expect(upsertFinancialSummary).toHaveBeenCalledWith(CLIENT_ID, {
      annual_income: 95000,
      risk_tolerance: 'moderate',
      target_retirement_age: 65,
    })
  })

  it('does not send an update when no profile fields changed', async () => {
    renderClientInfo()
    await screen.findByRole('heading', { name: 'Alice Smith' })

    fireEvent.click(screen.getByRole('button', { name: 'Edit profile' }))
    fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Enter at least one profile change before saving.',
    )
    expect(updateClient).not.toHaveBeenCalled()
    expect(upsertFinancialSummary).not.toHaveBeenCalled()
  })

  it('displays API errors and keeps the edit form open', async () => {
    updateClient.mockRejectedValueOnce(new Error('Email is already in use.'))
    renderClientInfo()
    await screen.findByRole('heading', { name: 'Alice Smith' })

    fireEvent.click(screen.getByRole('button', { name: 'Edit profile' }))
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'other@example.com' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Email is already in use.')
    expect(screen.getByRole('dialog', { name: 'Edit Client Profile' })).toBeInTheDocument()
  })
})

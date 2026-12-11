// @vitest-environment jsdom
// 50% or more AI-generated code

import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import ClientDocuments from '../components/client_profile/ClientDocuments'
import {
  getClientPresentations,
  updateClientPresentationStatus,
} from '../api/client_presentations'

vi.mock('../api/client_presentations', () => ({
  getClientPresentations: vi.fn(),
  updateClientPresentationStatus: vi.fn(),
}))

const presentations = [
  {
    slug: 'corporate-introduction',
    name: 'Corporate Introduction',
    stage: 'Corporate Introduction',
    deck_url: null,
    status: 'not_started',
  },
  {
    slug: 'fc1-investment',
    name: 'FC1 Investment',
    stage: 'Investment Education',
    deck_url: null,
    status: 'not_started',
  },
  {
    slug: 'fc2-tax',
    name: 'FC2 Tax',
    stage: 'Tax Education',
    deck_url: null,
    status: 'in_progress',
  },
  {
    slug: 'fc3-insurance',
    name: 'FC3 Insurance',
    stage: 'Insurance Education',
    deck_url: null,
    status: 'not_started',
  },
]

beforeEach(() => {
  vi.clearAllMocks()
  getClientPresentations.mockResolvedValue(presentations)
  updateClientPresentationStatus.mockResolvedValue({
    status: 'completed',
    completed_at: '2026-12-05T01:00:00+00:00',
  })
})

afterEach(() => {
  cleanup()
})

describe('ClientDocuments', () => {
  it('shows the shared presentation list and updates its completed summary', async () => {
    render(<ClientDocuments clientId="c213c3d4-8c77-4cc1-8c7c-8d85c8c0f1df" />)

    expect(await screen.findByText('FC2 Tax')).toBeInTheDocument()
    expect(getClientPresentations).toHaveBeenCalledWith(
      'c213c3d4-8c77-4cc1-8c7c-8d85c8c0f1df',
    )
    expect(screen.getByRole('status')).toHaveTextContent(/0\s+of\s+4 completed\s+·\s+4 remaining/)
    expect(screen.getByLabelText('Status for FC2 Tax')).toHaveValue('in_progress')
    expect(screen.getAllByText('Deck link not configured')).toHaveLength(4)
    expect(screen.queryByRole('button', { name: /upload/i })).not.toBeInTheDocument()

    fireEvent.change(screen.getByLabelText('Status for FC2 Tax'), {
      target: { value: 'completed' },
    })

    await waitFor(() => {
      expect(screen.getByRole('status')).toHaveTextContent(/1\s+of\s+4 completed\s+·\s+3 remaining/)
    })
    expect(updateClientPresentationStatus).toHaveBeenCalledWith(
      'c213c3d4-8c77-4cc1-8c7c-8d85c8c0f1df',
      'fc2-tax',
      'completed',
    )
    const completedAt = '2026-12-05T01:00:00+00:00'
    expect(screen.getByRole('time')).toHaveAttribute('datetime', completedAt)
    expect(screen.getByRole('time')).toHaveTextContent(
      `Completed ${new Date(completedAt).toLocaleDateString()}`,
    )
  })
})

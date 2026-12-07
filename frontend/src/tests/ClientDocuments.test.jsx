// @vitest-environment jsdom
// 50% or more AI-generated code

import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import ClientDocuments from '../components/client_profile/ClientDocuments'
import { API_BASE_URL } from '../services/AuthApi'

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

const response = (body, ok = true) => ({
  ok,
  json: vi.fn().mockResolvedValue(body),
})

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn())
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('ClientDocuments', () => {
  it('shows the shared presentation list and updates its completed summary', async () => {
    fetch.mockResolvedValueOnce(response(presentations)).mockResolvedValueOnce(
      response({
        status: 'completed',
        completed_at: '2026-12-05T01:00:00+00:00',
      }),
    )

    render(<ClientDocuments clientId={7} />)

    expect(await screen.findByText('FC2 Tax')).toBeInTheDocument()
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
    expect(fetch).toHaveBeenLastCalledWith(
      `${API_BASE_URL}/clients/7/presentations/fc2-tax`,
      expect.objectContaining({ method: 'PUT' }),
    )
    const completedAt = '2026-12-05T01:00:00+00:00'
    expect(screen.getByRole('time')).toHaveAttribute('datetime', completedAt)
    expect(screen.getByRole('time')).toHaveTextContent(
      `Completed ${new Date(completedAt).toLocaleDateString()}`,
    )
  })
})

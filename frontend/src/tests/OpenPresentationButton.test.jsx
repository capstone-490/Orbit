import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import { getClientPresentations } from '../api/client_presentations'
import OpenPresentationButton from '../components/OpenPresentationButton'

vi.mock('../api/client_presentations', () => ({
  getClientPresentations: vi.fn(),
}))

describe('OpenPresentationButton', () => {
  let presentationWindow

  beforeEach(() => {
    vi.clearAllMocks()
    presentationWindow = {
      close: vi.fn(),
      location: { href: '' },
      opener: {},
    }
    vi.spyOn(window, 'open').mockReturnValue(presentationWindow)
  })

  afterEach(() => {
    cleanup()
    vi.restoreAllMocks()
  })

  it('maps a meeting type to the matching client deck and opens it', async () => {
    getClientPresentations.mockResolvedValue([
      { stage: 'Tax Education', deck_url: 'https://example.com/tax-deck' },
      { stage: 'Investment Education', deck_url: 'https://example.com/investment-deck' },
    ])

    render(<OpenPresentationButton clientId="client-1" meetingType="investment" />)
    fireEvent.click(screen.getByRole('button', { name: 'Open Investment Education presentation' }))

    await waitFor(() => {
      expect(presentationWindow.location.href).toBe('https://example.com/investment-deck')
    })
    expect(getClientPresentations).toHaveBeenCalledWith('client-1')
    expect(presentationWindow.opener).toBeNull()
  })

  it('reports an unconfigured deck instead of leaving a blank tab open', async () => {
    getClientPresentations.mockResolvedValue([{ stage: 'Corporate Introduction', deck_url: null }])

    render(<OpenPresentationButton clientId="client-1" meetingType="introduction" />)
    fireEvent.click(
      screen.getByRole('button', { name: 'Open Corporate Introduction presentation' }),
    )

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'A deck link is not configured for this presentation.',
    )
    expect(presentationWindow.close).toHaveBeenCalledOnce()
  })

  it('does not render for meeting types without a presentation deck', () => {
    const { container } = render(
      <OpenPresentationButton clientId="client-1" meetingType="business" />,
    )
    expect(container).toBeEmptyDOMElement()
    expect(getClientPresentations).not.toHaveBeenCalled()
  })
})

import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import DevFeatureFlagBar from '../components/DevFeatureFlagBar'
import { useFeatureFlags } from '../context/useFeatureFlags'

vi.mock('../context/useFeatureFlags', () => ({
  useFeatureFlags: vi.fn(),
}))

function mockFlags({ serverFlags = {}, devOverrides = {}, setDevOverride = vi.fn() } = {}) {
  const isEnabled = vi.fn((name) =>
    name in devOverrides ? Boolean(devOverrides[name]) : Boolean(serverFlags[name]),
  )
  useFeatureFlags.mockReturnValue({
    serverFlags,
    devOverrides,
    setDevOverride,
    isEnabled,
  })
  return { setDevOverride, isEnabled }
}

describe('DevFeatureFlagBar', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  afterEach(() => {
    cleanup()
  })

  it('renders nothing when no flags are configured', () => {
    mockFlags()

    const { container } = render(<DevFeatureFlagBar />)

    expect(container).toBeEmptyDOMElement()
  })

  it('renders collapsed button with the total flag count', () => {
    mockFlags({ serverFlags: { ai_copilot: true, beta_ui: false } })

    render(<DevFeatureFlagBar />)

    expect(screen.getByRole('button', { name: 'Flags (2)' })).toBeInTheDocument()
    expect(screen.queryByText('Dev Flags')).not.toBeInTheDocument()
  })

  it('opens drawer with sorted flags and closes when clicking ✕', () => {
    mockFlags({
      serverFlags: { zeta_flag: true, alpha_flag: false },
    })

    render(<DevFeatureFlagBar />)
    fireEvent.click(screen.getByRole('button', { name: 'Flags (2)' }))

    expect(screen.getByText('Dev Flags')).toBeInTheDocument()

    const labels = screen.getAllByText(/alpha_flag|zeta_flag/).map((el) => el.textContent.trim())
    expect(labels).toEqual(['alpha_flag', 'zeta_flag'])

    fireEvent.click(screen.getByRole('button', { name: '✕' }))
    expect(screen.queryByText('Dev Flags')).not.toBeInTheDocument()
  })

  it('toggles flag override when clicking ON/OFF button', () => {
    const { setDevOverride } = mockFlags({
      serverFlags: { beta_feature: false },
    })

    render(<DevFeatureFlagBar />)
    fireEvent.click(screen.getByRole('button', { name: 'Flags (1)' }))

    fireEvent.click(screen.getByRole('button', { name: 'OFF' }))

    expect(setDevOverride).toHaveBeenCalledWith('beta_feature', true)
  })

  it('shows (local) marker and resets override when clicking ↺', () => {
    const { setDevOverride } = mockFlags({
      serverFlags: { alpha_flag: false },
      devOverrides: { alpha_flag: true },
    })

    render(<DevFeatureFlagBar />)
    fireEvent.click(screen.getByRole('button', { name: 'Flags (1)' }))

    expect(screen.getByText('alpha_flag (local)')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'ON' })).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: '↺' }))
    expect(setDevOverride).toHaveBeenCalledWith('alpha_flag', null)
  })
})

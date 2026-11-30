import { render, screen } from '@testing-library/react'
import { lazy } from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { FlaggedView } from '../components/FlaggedView'
import { useFeatureFlag } from '../context/useFeatureFlags'

vi.mock('../context/useFeatureFlags', () => ({
  useFeatureFlag: vi.fn(),
  useFeatureFlags: vi.fn(() => ({
    switching: false,
  })),
}))

const V1 = () => <div>Workspace V1</div>
const V2 = () => <div>Workspace V2</div>

describe('FlaggedView', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('renders default and custom fallback while loading', () => {
    useFeatureFlag.mockReturnValue({ enabled: false, loading: true })

    const { rerender } = render(<FlaggedView flag="use_v2_workspace" v1={V1} v2={V2} />)
    expect(useFeatureFlag).toHaveBeenCalledWith('use_v2_workspace')
    expect(screen.getByText('Loading...')).toBeInTheDocument()

    rerender(
      <FlaggedView flag="use_v2_workspace" v1={V1} v2={V2} fallback={<div>Custom spinner</div>} />,
    )
    expect(screen.getByText('Custom spinner')).toBeInTheDocument()
  })

  it.each([
    [false, 'Workspace V1', 'Workspace V2'],
    [true, 'Workspace V2', 'Workspace V1'],
  ])('renders active version when enabled=%s', (enabled, visibleText, hiddenText) => {
    useFeatureFlag.mockReturnValue({ enabled, loading: false })

    render(<FlaggedView flag="use_v2_workspace" v1={V1} v2={V2} />)

    expect(screen.getByText(visibleText)).toBeInTheDocument()
    expect(screen.queryByText(hiddenText)).not.toBeInTheDocument()
  })

  it('shows Suspense fallback while a lazy component resolves', async () => {
    useFeatureFlag.mockReturnValue({ enabled: true, loading: false })

    let resolveLazy
    const LazyV2 = lazy(
      () =>
        new Promise((resolve) => {
          resolveLazy = resolve
        }),
    )

    render(<FlaggedView flag="use_v2_workspace" v1={V1} v2={LazyV2} />)
    expect(screen.getByText('Loading...')).toBeInTheDocument()

    resolveLazy({ default: V2 })
    expect(await screen.findByText('Workspace V2')).toBeInTheDocument()
  })
})

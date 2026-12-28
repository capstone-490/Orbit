// Substantial AI assistance used; verified with frontend tests and production build.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import Login from '../pages/Login'

const refreshFlagsMock = vi.fn()

vi.mock('../context/useFeatureFlags', () => ({
  useFeatureFlags: () => ({ refreshFlags: refreshFlagsMock }),
}))

beforeEach(() => {
  refreshFlagsMock.mockReset()
  refreshFlagsMock.mockResolvedValue(undefined)
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

function LocationProbe() {
  const location = useLocation()

  return <span data-testid="location">{location.pathname}</span>
}

function renderLogin() {
  return render(
    <MemoryRouter>
      <Login />
      <LocationProbe />
    </MemoryRouter>,
  )
}

describe('Login', () => {
  it('renders email and password fields and accepts input', () => {
    renderLogin()

    const email = screen.getByLabelText('Email')
    const password = screen.getByLabelText('Password')
    fireEvent.change(email, { target: { value: 'advisor@example.com' } })
    fireEvent.change(password, { target: { value: 'secret' } })

    expect(email).toHaveValue('advisor@example.com')
    expect(password).toHaveValue('secret')
  })

  it('navigates to the meeting booking page', () => {
    renderLogin()

    fireEvent.click(screen.getByRole('link', { name: 'Book A Meeting' }))

    expect(screen.getByTestId('location')).toHaveTextContent('/book-meeting')
  })

  it('navigates to the account creation page', () => {
    renderLogin()

    fireEvent.click(screen.getByRole('link', { name: 'Create an account' }))

    expect(screen.getByTestId('location')).toHaveTextContent('/create-account')
  })

  it('toggles password visibility', () => {
    renderLogin()

    const password = screen.getByLabelText('Password')
    const toggle = screen.getByRole('button', { name: 'Show password' })

    expect(password).toHaveAttribute('type', 'password')
    fireEvent.click(toggle)
    expect(password).toHaveAttribute('type', 'text')
    const hideToggle = screen.getByRole('button', { name: 'Hide password' })
    expect(hideToggle).toBeInTheDocument()
    fireEvent.click(hideToggle)
    expect(password).toHaveAttribute('type', 'password')
  })

  it('uses native validation before submitting empty credentials', () => {
    const fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
    renderLogin()

    fireEvent.click(screen.getByRole('button', { name: 'Sign In' }))

    expect(screen.getByLabelText('Email')).toBeInvalid()
    expect(screen.getByLabelText('Password')).toBeInvalid()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('selects the advisor workspace tab', () => {
    renderLogin()

    fireEvent.click(screen.getByRole('tab', { name: 'Advisor Workspace' }))

    expect(screen.getByRole('tab', { name: 'Advisor Workspace' })).toHaveAttribute(
      'aria-selected',
      'true',
    )
  })

  it('toggles remember this device', () => {
    renderLogin()

    const rememberDevice = screen.getByRole('checkbox', { name: 'Remember this device' })

    expect(rememberDevice).not.toBeChecked()
    fireEvent.click(rememberDevice)
    expect(rememberDevice).toBeChecked()
  })

  it('shows a loading state while the login request is pending', async () => {
    let resolveLogin
    vi.stubGlobal(
      'fetch',
      vi.fn(
        () =>
          new Promise((resolve) => {
            resolveLogin = resolve
          }),
      ),
    )
    renderLogin()

    fireEvent.change(screen.getByLabelText('Email'), {
      target: { value: 'advisor@example.com' },
    })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'secret' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign In' }))

    expect(screen.getByRole('button', { name: 'Signing in...' })).toBeDisabled()
    resolveLogin({ ok: true, status: 200, json: async () => ({}) })
    await waitFor(() => expect(screen.getByRole('button', { name: 'Sign In' })).toBeEnabled())
  })

  it('displays the API error when credentials are rejected', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => ({
        ok: false,
        status: 401,
        json: async () => ({ detail: 'Invalid credentials.' }),
      })),
    )
    renderLogin()

    fireEvent.change(screen.getByLabelText('Email'), {
      target: { value: 'advisor@example.com' },
    })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'wrong' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign In' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid credentials.')
  })

  it('navigates to the workspace and refreshes flags after a successful login', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => ({
        ok: true,
        status: 200,
        json: async () => ({
          expires_in: 3600,
          advisor: {
            identity_id: '0195a1b2-c3d4-7e5f-8a9b-0c1d2e3f4a5b',
            email: 'advisor@example.com',
            display_name: 'Jane Doe',
          },
        }),
      })),
    )
    renderLogin()

    fireEvent.change(screen.getByLabelText('Email'), {
      target: { value: 'advisor@example.com' },
    })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'secret' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign In' }))

    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/dashboard'))
    expect(refreshFlagsMock).toHaveBeenCalledOnce()
  })
})

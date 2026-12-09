import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { registerAdvisor } from '../api/auth'
import CreateAccount from '../pages/CreateAccount'

vi.mock('../api/auth', () => ({
  registerAdvisor: vi.fn(),
}))

function renderRegistration() {
  return render(
    <MemoryRouter>
      <CreateAccount />
    </MemoryRouter>,
  )
}

function fillForm({
  displayName = 'Test Advisor',
  organizationName = '',
  email = 'advisor@example.com',
  password = 'SecurePassword123',
  confirmPassword = password,
} = {}) {
  fireEvent.change(screen.getByLabelText(/^full name$/i), {
    target: { value: displayName },
  })
  if (organizationName) {
    fireEvent.change(screen.getByLabelText(/practice \/ organization/i), {
      target: { value: organizationName },
    })
  }
  fireEvent.change(screen.getByLabelText(/^email$/i), {
    target: { value: email },
  })
  fireEvent.change(screen.getByLabelText(/^password$/i), {
    target: { value: password },
  })
  fireEvent.change(screen.getByLabelText(/^confirm password$/i), {
    target: { value: confirmPassword },
  })
}

function submitForm() {
  fireEvent.click(screen.getByRole('button', { name: /^create account$/i }))
}

describe('CreateAccount', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  afterEach(() => {
    cleanup()
  })

  it('renders the registration form', () => {
    renderRegistration()

    expect(screen.getByRole('heading', { name: /create your account/i })).toBeInTheDocument()
    expect(screen.getByLabelText(/^full name$/i)).toBeInTheDocument()
    expect(screen.getByLabelText(/practice \/ organization/i)).toBeInTheDocument()
    expect(screen.getByLabelText(/^email$/i)).toBeInTheDocument()
    expect(screen.getByLabelText(/^password$/i)).toBeInTheDocument()
    expect(screen.getByLabelText(/^confirm password$/i)).toBeInTheDocument()
  })

  it('registers an advisor with valid details', async () => {
    registerAdvisor.mockResolvedValue({
      identity_id: '0195a1b2-c3d4-7e5f-8a9b-0c1d2e3f4a5b',
      display_name: 'Test Advisor',
      email: 'advisor@example.com',
    })

    renderRegistration()
    fillForm({ organizationName: 'Maple Leaf Advisory' })
    submitForm()

    await waitFor(() => {
      expect(registerAdvisor).toHaveBeenCalledWith({
        display_name: 'Test Advisor',
        email: 'advisor@example.com',
        password: 'SecurePassword123',
        organization_name: 'Maple Leaf Advisory',
        timezone: expect.any(String),
      })
    })

    expect(await screen.findByText(/account created successfully/i)).toBeInTheDocument()
  })

  it('rejects mismatched passwords', () => {
    renderRegistration()
    fillForm({ confirmPassword: 'DifferentPassword123' })
    submitForm()

    expect(screen.getByRole('alert')).toHaveTextContent(/passwords do not match/i)
    expect(registerAdvisor).not.toHaveBeenCalled()
  })

  it('displays a duplicate email error', async () => {
    registerAdvisor.mockRejectedValue(new Error('An account with this email already exists.'))

    renderRegistration()
    fillForm()
    submitForm()

    expect(await screen.findByRole('alert')).toHaveTextContent(/already exists/i)
  })

  it('toggles password visibility', () => {
    renderRegistration()

    const password = screen.getByLabelText(/^password$/i)

    expect(password).toHaveAttribute('type', 'password')

    fireEvent.click(screen.getByRole('button', { name: /^show password$/i }))

    expect(password).toHaveAttribute('type', 'text')
  })

  it('disables submission while registration is pending', async () => {
    registerAdvisor.mockReturnValue(new Promise(() => {}))

    renderRegistration()
    fillForm()
    submitForm()

    expect(await screen.findByRole('button', { name: /creating account/i })).toBeDisabled()
  })
})

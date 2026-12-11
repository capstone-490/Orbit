import { cleanup, render, screen } from '@testing-library/react'
import { Outlet } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import App from '../App'

// Bypass feature flag loading and always render V1.
vi.mock('../context/FeatureFlagsContext', () => ({
  FeatureFlagsProvider: ({ children }) => children,
}))
vi.mock('../components/FlaggedView', () => ({
  FlaggedView: ({ v1: Component }) => <Component />,
}))
vi.mock('../components/DevFeatureFlagBar', () => ({
  default: () => null,
}))

// Bypass auth check in route tests so protected routes do not redirect to /login.
vi.mock('../components/dashboard/AdvisorLayout', () => ({
  default: () => <Outlet />,
}))

// Mock dashboard and workspace pages to isolate route testing from API fetches.
vi.mock('../pages/AdvisorDashboard', () => ({
  default: () => <h1>Dashboard page</h1>,
}))
vi.mock('../pages/Clients', () => ({
  default: () => <h1>Clients</h1>,
}))
vi.mock('../pages/Tasks', () => ({
  default: () => <h1>Tasks</h1>,
}))
vi.mock('../pages/FollowUps', () => ({
  default: () => <h1>Follow-Ups</h1>,
}))
vi.mock('../pages/Calendar', () => ({
  default: () => <h1>Calendar</h1>,
}))

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  window.history.pushState({}, '', '/')
})

describe('App routes', () => {
  it('renders the create account page', async () => {
    window.history.pushState({}, '', '/create-account')
    render(<App />)
    expect(await screen.findByRole('heading', { name: /create your account/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /create account/i })).toBeInTheDocument()
  })

  it('renders the book a meeting page', async () => {
    window.history.pushState({}, '', '/book-meeting')
    render(<App />)
    expect(await screen.findByRole('heading', { name: /welcome to orbit/i })).toBeInTheDocument()
  })

  it('renders the dashboard page', async () => {
    window.history.pushState({}, '', '/dashboard')
    render(<App />)
    expect(await screen.findByRole('heading', { name: 'Dashboard page' })).toBeInTheDocument()
  })

  it.each([
    ['/clients', /clients/i],
    ['/tasks', /tasks/i],
    ['/follow-ups', /follow-ups/i],
    ['/calendar', /calendar/i],
  ])('renders the page at %s', async (route, heading) => {
    window.history.pushState({}, '', route)
    render(<App />)
    expect(await screen.findByRole('heading', { name: heading })).toBeInTheDocument()
  })
})

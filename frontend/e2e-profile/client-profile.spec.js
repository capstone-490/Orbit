import { randomUUID } from 'node:crypto'
import { expect, test } from '@playwright/test'

const API = 'http://127.0.0.1:18001/api/v2'

test('opens a client and loads every profile tab', async ({ page }) => {
  const email = `profile-${randomUUID()}@example.com`
  const password = 'Profile-test-password-2026!'
  const clientName = 'Profile Test Client'

  const registration = await page.request.post(`${API}/auth/register`, {
    data: { display_name: 'Profile Test Advisor', email, password, timezone: 'UTC' },
  })
  expect(registration.status(), await registration.text()).toBe(201)

  const login = await page.request.post(`${API}/auth/login`, { data: { email, password } })
  expect(login.status(), await login.text()).toBe(200)

  const client = await page.request.post(`${API}/clients`, {
    data: { display_name: clientName },
  })
  expect(client.status(), await client.text()).toBe(201)

  const { id: clientId } = await client.json()
  const snapshot = await page.request.post(`${API}/clients/${clientId}/financial-snapshots`, {
    data: { incomes: [{ description: 'Test salary', amount: 12000, frequency: 'annually' }] },
  })
  expect(snapshot.status(), await snapshot.text()).toBe(201)

  const errors = []
  page.on('pageerror', (error) => errors.push(error.message))
  page.on('requestfailed', (request) => {
    const url = new URL(request.url())
    const failure = request.failure()?.errorText
    if (url.origin === 'http://127.0.0.1:18001' && failure !== 'net::ERR_ABORTED') {
      errors.push(`${failure} ${url.pathname}`)
    }
  })
  page.on('response', (response) => {
    const url = new URL(response.url())
    if (url.origin === 'http://127.0.0.1:18001' && response.status() >= 400) {
      errors.push(`${response.status()} ${url.pathname}`)
    }
  })

  await page.goto('/clients')
  await page.getByRole('link', { name: `View ${clientName} information` }).click()
  await expect(page.getByRole('heading', { name: clientName })).toBeVisible()

  const panel = page.getByRole('tabpanel')
  const tabs = [
    {
      name: 'Overview',
      loaded: [
        'No financial goals added yet',
        'No protection needs added yet',
        'No actionable issues available yet',
      ],
    },
    { name: 'Timeline', loaded: ['No meetings, tasks, or notes recorded yet.'] },
    {
      name: 'Financial Snapshot',
      loaded: ['No expenses added yet.', 'No assets added yet.', 'No debts added yet.'],
    },
    { name: 'Tasks', loaded: ['No tasks assigned to this client yet.'] },
    { name: 'Meetings', loaded: ['No meetings yet'] },
    { name: 'Notes', loaded: ['No notes yet'] },
    { name: 'Documents', loaded: [/0 of \d+ completed/] },
  ]

  await expect(page.getByRole('tab')).toHaveCount(tabs.length)
  for (const { name, loaded } of tabs) {
    await test.step(`Load ${name}`, async () => {
      const tab = page.getByRole('tab', { name, exact: true })
      await tab.click()
      await expect(tab).toHaveAttribute('aria-selected', 'true')
      for (const text of loaded) {
        await expect(panel.getByText(text)).toBeVisible()
      }
      if (name === 'Financial Snapshot') {
        await expect(panel.getByLabel('Income description')).toHaveValue('Test salary')
      }
      await expect(page.getByRole('alert')).toHaveCount(0)
      expect(errors).toEqual([])
    })
  }
})

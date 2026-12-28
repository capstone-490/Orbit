import process from 'node:process'
import { defineConfig, devices } from '@playwright/test'

export default defineConfig({
  testDir: './e2e-profile',
  outputDir: './test-results/profile',
  timeout: 60_000,
  expect: { timeout: 15_000 },
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: [['list'], ['html', { open: 'never', outputFolder: './playwright-report/profile' }]],
  use: {
    ...devices['Desktop Chrome'],
    baseURL: 'http://127.0.0.1:15173',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  webServer: {
    command:
      'node node_modules/vite/bin/vite.js --config vite.profile-e2e.config.js --host 127.0.0.1 --port 15173 --strictPort',
    url: 'http://127.0.0.1:15173',
    env: { VITE_API_URL: 'http://127.0.0.1:18001/api/v2' },
    reuseExistingServer: false,
    timeout: 60_000,
  },
})

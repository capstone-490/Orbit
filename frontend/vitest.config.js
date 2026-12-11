import react from '@vitejs/plugin-react'
import { configDefaults, coverageConfigDefaults, defineConfig } from 'vitest/config'
import '@testing-library/jest-dom/vitest'

export default defineConfig({
  plugins: [react()],
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/tests/setup.js'],
    globals: true,
    exclude: [...configDefaults.exclude, 'e2e/**', 'src/v2/**'],
    include: [
      'src/tests/**/*.{test,spec}.{js,mjs,cjs,ts,mts,cts,jsx,tsx}',
      'src/**/*.{test,spec}.{js,mjs,cjs,ts,mts,cts,jsx,tsx}',
    ],
    coverage: {
      provider: 'v8',
      reporter: ['text', 'lcov'],
      reportsDirectory: './coverage',
      include: ['src/**/*.{js,jsx,ts,tsx}'],
      exclude: [...coverageConfigDefaults.exclude, 'src/v2/**', '**/src/v2/**'],
      thresholds: {
        statements: 60,
        branches: 60,
        functions: 60,
        lines: 60,
      },
    },
  },
})

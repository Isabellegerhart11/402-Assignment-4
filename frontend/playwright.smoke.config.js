import { defineConfig } from '@playwright/test'

const channel = process.env.SMOKE_BROWSER_CHANNEL || (process.env.CI ? undefined : 'chrome')

export default defineConfig({
  testDir: './tests',
  testMatch: 'workstation.smoke.spec.js',
  timeout: 120_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  forbidOnly: true,
  retries: 0,
  reporter: [['line']],
  outputDir: process.env.SMOKE_ARTIFACT_DIR || 'test-results/smoke',
  use: {
    baseURL: process.env.SMOKE_BASE_URL || 'http://127.0.0.1:5174',
    browserName: 'chromium',
    channel,
    headless: true,
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
  },
})

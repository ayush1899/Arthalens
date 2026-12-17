import { defineConfig, devices } from '@playwright/test';

// E2E runs against a running stack. Set E2E_BASE_URL to the proxy URL
// (default http://localhost:8080) before running `npm run e2e`.
export default defineConfig({
  testDir: './e2e',
  timeout: 30_000,
  expect: { timeout: 5_000 },
  retries: 0,
  reporter: [['list']],
  use: {
    baseURL: process.env.E2E_BASE_URL || 'http://localhost:8080',
    trace: 'on-first-retry',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
});

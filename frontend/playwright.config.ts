import { defineConfig, devices } from '@playwright/test';

// E2E runs against a running stack. Set E2E_BASE_URL to the proxy URL
// ArthaLens reserves its dedicated frontend port 5174.
export default defineConfig({
  ...(process.env.LOCAL_SMOKE === '1' ? {
    webServer: {
      command: 'python -m scripts.demo_smoke',
      cwd: '../backend',
      url: 'http://127.0.0.1:18743/login',
      timeout: 240000,
    },
  } : {}),
  testDir: './e2e',
  timeout: 30_000,
  expect: { timeout: 5_000 },
  retries: 0,
  reporter: [['list']],
  use: {
    baseURL: process.env.LOCAL_SMOKE === '1' ? 'http://127.0.0.1:18743' : process.env.E2E_BASE_URL || 'http://127.0.0.1:5174',
    trace: 'on-first-retry',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'], channel: process.env.PLAYWRIGHT_CHANNEL } }],
});

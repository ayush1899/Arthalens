import { expect, test } from '@playwright/test';

// End-to-end smoke test. Requires the full stack running (docker compose up)
// and the demo data seeded. Uses the seeded demo user.
const DEMO_EMAIL = 'user@example.com';
const DEMO_PASSWORD = 'User@12345';

test('login and view the DEMO-labelled overview', async ({ page }) => {
  await page.goto('/login');
  await page.getByLabel('Email').fill(DEMO_EMAIL);
  await page.getByLabel('Password', { exact: true }).fill(DEMO_PASSWORD);
  await page.getByRole('button', { name: /sign in/i }).click();

  await expect(page).toHaveURL(/\/$/);
  // The global DEMO badge must be visible so data mode is never ambiguous.
  await expect(page.getByText('DEMO DATA')).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible();
});

test('news page shows verification labels', async ({ page }) => {
  await page.goto('/login');
  await page.getByLabel('Email').fill(DEMO_EMAIL);
  await page.getByLabel('Password', { exact: true }).fill(DEMO_PASSWORD);
  await page.getByRole('button', { name: /sign in/i }).click();
  await page.goto('/news');
  await expect(page.getByRole('heading', { name: /Verified News/i })).toBeVisible();
});

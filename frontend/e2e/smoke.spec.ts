import { expect, test } from '@playwright/test';

// End-to-end smoke test. Requires the full stack running (docker compose up)
// and the demo data seeded. Uses the seeded demo user.
const DEMO_EMAIL = 'user@example.com';
const DEMO_PASSWORD = 'User@12345';

test('login and view the DEMO-labelled overview', async ({ page }) => {
  await page.goto('/login');
  await page.getByLabel('Email').fill(DEMO_EMAIL);
  await page.getByLabel('Password', { exact: true }).fill(DEMO_PASSWORD);
  const login = page.waitForResponse((response) =>
    response.url().includes('/api/auth/login') && response.status() === 200,
  );
  const me = page.waitForResponse((response) =>
    response.url().includes('/api/auth/me') && response.status() === 200,
  );
  const meta = page.waitForResponse((response) =>
    response.url().includes('/api/meta') && response.status() === 200,
  );
  await page.getByRole('button', { name: /sign in/i }).click();
  await login;
  await me;
  await meta;
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible();
  await expect(page.getByText(/DELAYED DATA|DEMO DATA/).first()).toBeVisible();
});

test('news page shows verification labels', async ({ page }) => {
  await page.goto('/login');
  await page.getByLabel('Email').fill(DEMO_EMAIL);
  await page.getByLabel('Password', { exact: true }).fill(DEMO_PASSWORD);
  const login = page.waitForResponse((response) =>
    response.url().includes('/api/auth/login') && response.status() === 200,
  );
  const me = page.waitForResponse((response) =>
    response.url().includes('/api/auth/me') && response.status() === 200,
  );
  await page.getByRole('button', { name: /sign in/i }).click();
  await login;
  await me;
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible();
  await page.getByRole('link', { name: 'News', exact: true }).click();
  await expect(page.getByRole('heading', { name: /Verified News/i })).toBeVisible();
});

import { expect, test } from '@playwright/test';

test('market workspace resizes and keeps navigation and chart controls usable', async ({ page }) => {
  test.setTimeout(90000);
  const errors: string[] = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto('/login');
  await page.getByLabel('Email').fill('user@example.com');
  await page.getByLabel('Password', { exact: true }).fill('User@12345');
  await page.getByRole('button', { name: /sign in/i }).click();
  await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible({ timeout: 15000 });
  await expect(page.getByRole('button', { name: '21D' })).toBeVisible({ timeout: 15000 });
  for (const width of [320, 390, 768, 1024, 1440, 1920]) {
    await page.setViewportSize({ width, height: 900 });
    await expect.poll(() => page.evaluate(() => ({
      width: window.innerWidth,
      overflow: document.documentElement.scrollWidth > window.innerWidth
        ? Array.from(document.querySelectorAll('body *')).filter(n => n.getBoundingClientRect().right > window.innerWidth + 1)
          .slice(0, 6).map(n => n.tagName + ' ' + n.className + ' ' + n.getBoundingClientRect().right)
        : [],
      page: document.documentElement.scrollWidth,
    }))).toEqual({ width, overflow: [], page: width });
    await expect(page.getByRole('img', { name: /closing prices/ })).toBeVisible();
    await page.getByRole('button', { name: '21D' }).click();
    await expect(page.getByRole('button', { name: '21D' })).toHaveAttribute('aria-pressed', 'true');
    await page.getByLabel('Toggle colour theme').click();
    if (width < 900) {
      await page.getByLabel('Open navigation').click();
      await expect(page.getByRole('link', { name: 'Markets', exact: true })).toBeVisible();
      await page.keyboard.press('Escape');
      await expect(page.getByRole('link', { name: 'Markets', exact: true })).toBeHidden();
    }
    if (width === 390 || width === 1440) {
      await page.evaluate(() => window.scrollTo(0, 0));
      await expect(page.getByRole('heading', { name: 'Overview' })).toBeInViewport();
      await page.screenshot({ path: test.info().outputPath('overview-' + width + '.png') });
    }
  }
  expect(errors).toEqual([]);
});

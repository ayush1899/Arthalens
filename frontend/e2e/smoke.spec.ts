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

test('Forecast Lab shows cross-asset opening outlook and confidence scale', async ({ page }) => {
  const provenance = {
    provider_name: 'open-historical-yahoo',
    mode: 'DELAYED',
    source_url: 'https://query1.finance.yahoo.com/',
    exchange_or_institution: 'Yahoo Finance; underlying exchange feed unverified',
    retrieved_at: '2025-01-02T10:00:00Z',
    market_timestamp: '2025-01-02T09:30:00Z',
    data_class: 'delayed',
    delay_seconds: 0,
    licence: 'unknown',
    quality: 'ok',
    validation: 'passed',
    last_successful_update: '2025-01-02T10:00:00Z',
    is_stale: false,
    staleness_reason: null,
    raw_record_id: 'test',
  };
  await page.route('**/api/forecast/learning-status*', (route) =>
    route.fulfill({
      json: {
        symbol: 'ALL',
        horizon: 'ALL',
        total_predictions: 26,
        scored_predictions: 6,
        pending_predictions: 20,
        correct_predictions: 4,
        accuracy: 0.6667,
        accuracy_percent: 66.7,
        brier_score: 0.42,
        calibration_bins: [{
          confidence_bucket: '6-7',
          average_confidence: 0.65,
          empirical_accuracy: 0.67,
          samples: 6,
        }],
        recent_outcomes: [],
        learning_method: 'Measured realised outcomes update the rolling empirical prior.',
        minimum_samples_for_blend: 20,
        learning_status: 'learning',
      },
    }),
  );
  await page.route('**/api/forecast/daily-report', (route) =>
    route.fulfill({
      json: {
        report_date: '2025-01-02',
        generated_at: '2025-01-02T10:00:00Z',
        data_mode: 'DELAYED',
        coverage: {
          supported_assets: 1,
          covered_equities: 1,
          covered_indices: 0,
          covered_metals: 0,
          usable_opening_outlooks: 1,
          abstained: 0,
          universe_note: 'Tracked universe test data.',
        },
        breadth: { positive: 1, negative: 0, abstained_or_flat: 0 },
        items: [{
          symbol: 'RELIANCE',
          name: 'Reliance Industries Ltd',
          asset_class: 'equity',
          sector: 'Energy',
          price: 1250,
          price_unit: 'INR',
          latest_bar_date: '2025-01-02',
          opening_outlook: {
            direction: 'positive',
            probabilities: { positive: 0.87, negative: 0.08, flat: 0.05 },
            confidence_score: 8.7,
            confidence_probability_pct: 87,
            abstained: false,
            abstain_reasons: [],
            out_of_sample_performance: { directional_accuracy: 0.86, log_loss: 0.6, brier: 0.4, ece_up: 0.05 },
            label: 'Next session opening gap vs previous close',
          },
          abstained: false,
          abstain_reasons: [],
          provenance,
        }],
        disclaimer: 'Research scenarios only, not personalized investment advice.',
      },
    }),
  );
  await page.route('**/api/forecast/RELIANCE*', (route) =>
    route.fulfill({
      json: {
        symbol: 'RELIANCE',
        horizon: '1d',
        horizon_label: 'next trading session',
        signal: 'insufficient_confidence',
        abstained: true,
        abstain_reasons: ['demo_data'],
        probabilities: null,
        model_confidence: 0,
        confidence_score: null,
        provenance,
        created_at: '2025-01-02T10:00:00Z',
        expires_at: '2025-01-03T10:00:00Z',
        disclaimer: 'Research only.',
      },
    }),
  );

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
  await page.getByRole('link', { name: 'Forecast Lab', exact: true }).click();

  await expect(page.getByRole('heading', { name: 'Forecast Lab' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Forecast quality' })).toBeVisible();
  await expect(page.getByText('66.7%')).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Next-session outlook' })).toBeVisible();
  await expect(page.getByText('positive open', { exact: true })).toBeVisible();
  await expect(page.getByText('8.7 / 10')).toBeVisible();
});

test('Forecast Lab separates demo coverage from broker options', async ({ page }) => {
  test.skip(process.env.LOCAL_SMOKE !== '1', 'Requires the disposable demo server');
  await page.goto('/login');
  await page.getByLabel('Email').fill(DEMO_EMAIL);
  await page.getByLabel('Password', { exact: true }).fill(DEMO_PASSWORD);
  await page.getByRole('button', { name: /sign in/i }).click();
  await expect(page).toHaveURL(/\/$/);
  await page.getByRole('link', { name: 'Forecast Lab', exact: true }).click();
  await expect(page.getByText(/DEMO · Staged daily history/)).toBeVisible({ timeout: 15000 });
  await page.getByText(/Upstox option chain/).click();
  await page.getByLabel('Contract expiry').fill('2027-01-28');
  await page.getByRole('button', { name: 'Fetch chain' }).click();
  await expect(page.getByText(/Chain unavailable/)).toBeVisible();
});

test('Research desk indexes a private filing and checks ranking availability', async ({ page }) => {
  test.skip(process.env.LOCAL_SMOKE !== '1', 'Disposable database only');
  await page.goto('/login');
  await page.getByLabel('Email').fill(DEMO_EMAIL);
  await page.getByLabel('Password', { exact: true }).fill(DEMO_PASSWORD);
  await page.getByRole('button', { name: /sign in/i }).click();
  await page.getByRole('link', { name: 'Forecast Lab', exact: true }).click();
  await page.getByText(/Research desk/).click();
  await expect(page.getByText(/No published observations/)).toBeVisible();
  await page.route('**/intelligence/reference**', route=>route.fulfill({json:{
    source:'Test feed',symbol:'TEST',rows:[{date:'2024-01-01',close:123}],actions:[]}}));
  await page.getByText(/Public history ·/).click();
  await page.getByRole('button',{name:'Fetch public history'}).click();
  await expect(page.getByText(/Test feed · TEST/)).toBeVisible();
  await page.getByRole('tab', {name:'Private filings'}).click();
  await expect(page.getByLabel('Hindi financial headline')).toBeVisible();
  await page.locator('input[type=file]').first().setInputFiles({
    name: 'annual.txt', mimeType: 'text/plain', buffer: Buffer.from('Operating margin improved in the test period.')
  });
  await page.getByLabel('Source reference').fill('Browser fixture');
  await page.getByLabel('Publication time').fill('2024-01-01T09:00');
  await page.getByRole('button',{name:'Index filing'}).click();
  await expect(page.getByText(/Filing indexed/)).toBeVisible();
  await page.getByLabel('Search your filings').fill('margin');
  await page.getByRole('button',{name:'Find passages'}).click();
  await expect(page.getByText(/Browser fixture/)).toBeVisible();
  await page.getByRole('tab',{name:'Stock rankings'}).click();
  await expect(page.getByText(/No ranking experiments/)).toBeVisible();
  await page.getByRole('tab',{name:'Open data results'}).click();
  await expect(page.getByText(/Historical research across India/)).toBeVisible();
  await expect(page.getByText(/OECD Financial market|No audited training run/)).toBeVisible();
});

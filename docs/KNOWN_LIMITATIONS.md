# Known Limitations

Honesty is a product requirement. This lists what is **not** done or **not**
real, so nothing is over-claimed.

## Data

- **DEMO mode by default.** All prices, indices, news, gold, FD rates and macro
  values are deterministic **fixtures** — not real, not live. They exist to
  exercise the app safely without a data licence.
- No licensed live adapter ships enabled. NSE/BSE/IBJA/MCX require commercial
  licences; broker data requires the user's own credentials. The adapters are
  interfaces + configuration, verified structurally, not against live feeds.
- Demo article/document URLs use the reserved `.invalid` TLD so no real citation
  is implied.

## Forecasting

- The baseline logistic model **does not beat baselines** on the synthetic demo
  data, so the forecast service **abstains** by design. This is correct, honest
  behaviour — not a bug.
- Reported metrics come from synthetic data and **do not** indicate any
  live-market edge.
- Backtests do not yet apply transaction costs, slippage, turnover, liquidity
  constraints, point-in-time fundamentals, survivorship-bias-free universes,
  bootstrap confidence intervals, or regime breakdowns on **real** data. The
  engine is structured for these; they are future work.
- Intraday forecasting is disabled (requires licensed intraday data).

## Advice & trading

- **Personalized investment advice is disabled** behind a feature flag pending
  legal review / SEBI registration.
- **Real-money trading is disabled.** Only paper trading works; the broker
  execution path is adapter-stubbed and gated by the compliance checklist.

## Platform / environment

- Rate limiting is in-memory per instance; use a shared (Redis) limiter + WAF at
  scale.
- The CSV portfolio import expects a simple schema
  (`symbol,txn_type,quantity,price,trade_date[,exchange,fees]`).
- Peer lists, sector maps and fundamentals in DEMO are derived deterministically,
  labelled by basis (never "reported").
- The container stack is defined and the compose config validates, but building/
  running images requires a working Docker daemon (not available in every build
  environment). The backend is independently verified via uvicorn + SQLite and
  the frontend via a production build.
- No public deployment is claimed. `render.yaml` is provided and ready; a live
  URL should only be asserted after the DEPLOYMENT.md checklist passes.

## Accessibility

- Targets WCAG 2.2 AA: keyboard navigation, focus states, non-colour-only
  change indicators (glyph + sign + aria-label), labelled controls, skip link.
  A full audit (screen-reader pass, automated axe sweep on every page) is
  recommended before public launch.

## Testing

- Backend coverage is ~87% with meaningful assertions on financial maths,
  provenance labelling, permissions and leakage. Frontend has unit/component
  tests plus Playwright smoke E2E; deeper component coverage is future work.

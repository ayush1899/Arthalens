# API

Base path: `/api`. Interactive docs: `/api/docs` (Swagger) and `/api/redoc`.
OpenAPI JSON: `/api/openapi.json`.

Authentication is a short-lived JWT **access** token (Bearer header) plus a
rotating **refresh** token in an HttpOnly cookie. Every response includes
`X-Data-Mode` and `X-Request-ID` headers.

## Conventions

- Errors: `{"error": {"code": "...", "message": "...", "details": ...}}`.
- Data payloads carry a `provenance` object (see ARCHITECTURE.md).
- Timestamps are ISO-8601 UTC; the UI renders them in IST.

## Meta & health

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/health/live` | — | Liveness |
| GET | `/health/ready` | — | Readiness (DB, Redis) |
| GET | `/health` | — | Basic health + data mode |
| GET | `/meta` | — | Product name, data mode, disclaimers, feature flags, provider health |
| GET | `/metrics` | — | Prometheus metrics (served at root `/metrics`) |

## Auth

| Method | Path | Description |
|--------|------|-------------|
| POST | `/auth/register` | Create account (returns demo verify token header in non-prod) |
| POST | `/auth/login` | Login; sets cookies, returns access token |
| POST | `/auth/refresh` | Rotate refresh token |
| POST | `/auth/logout` | Revoke current session |
| GET | `/auth/me` | Current user |
| GET | `/auth/sessions` · DELETE `/auth/sessions/{id}` | Device/session management |
| POST | `/auth/verify-email` · `/auth/password-reset/request` · `/auth/password-reset/confirm` | Account lifecycle |
| POST | `/auth/mfa/setup` · `/auth/mfa/confirm` · `/auth/mfa/disable` | TOTP MFA |
| PUT | `/auth/suitability` | Store suitability profile (advice stays flagged off) |
| GET | `/auth/export` · DELETE `/auth/account` | Data export / account deletion |

## Market

`GET /market/indices`, `/market/status`, `/market/breadth`, `/market/movers`,
`/market/heatmap`, `/market/quote/{symbol}`, `/market/macro`.

## Stocks

`GET /stocks/search?q=`, `/stocks/{symbol}`, `/stocks/{symbol}/history`,
`/stocks/{symbol}/filings`, `/stocks/{symbol}/corporate-actions`.

## News

`GET /news` (filters: `symbol, sector, event_category, tier, verification_status,
impact, limit, offset`), `GET /news/{id}` (evidence + verification records).

## Gold & FD

`GET /gold/prices`, `/gold/overview`, `/gold/history`.
`GET /fd/products`, `POST /fd/calculate`, `GET /fd/ladder`.

## Portfolio / Watchlist / Alerts (auth, per-user)

`/portfolios` CRUD, `/portfolios/{id}/transactions`, `/portfolios/{id}/import`
(CSV). `/watchlists` CRUD + items. `/alerts` CRUD + `/alerts/{id}/test`.

## Paper trading (auth)

`GET /paper/account`, `POST /paper/preview`, `POST /paper/orders`
(`Idempotency-Key` header), `GET /paper/orders`, `GET /paper/report`.

## Forecast (auth)

`GET /forecast/daily-report` returns one persisted daily cross-asset report per
IST date and data mode. The report includes next-session opening-gap scenarios
for the tracked equity/index universe and USD gold/silver futures proxies;
unsupported or insufficient-evidence forecasts abstain.

`GET /forecast/{symbol}?horizon=1d|5d|20d`, `GET /forecast/models`,
`POST /forecast/{symbol}/backtest` (analyst/admin).

## Admin (admin role)

`/admin/providers`, `/admin/health`, `/admin/provider-health`,
`/admin/ingestion-runs`, `/admin/data-quality`, `/admin/feature-flags`,
`/admin/news-sources`, `/admin/calendar`, `/admin/corrections`, `/admin/users`,
`/admin/users/{id}/roles`, `/admin/audit-logs`.

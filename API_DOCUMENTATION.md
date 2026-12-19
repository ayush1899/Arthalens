# API Documentation

The FastAPI OpenAPI documentation is served at:

- Local backend: `http://localhost:8000/api/docs`
- Docker proxy: `http://localhost:8080/api/docs`
- OpenAPI JSON: `/api/openapi.json`

## Authentication

Login with `POST /api/auth/login`. The response contains a short-lived access token.
The refresh token is stored in an HTTP-only cookie and access cookies can also be used
by same-site clients. Send bearer tokens with protected endpoints:

```text
Authorization: Bearer <access_token>
```

## Core groups

- `/api/auth/*` — registration, login, refresh, logout, MFA, account lifecycle
- `/api/market/*` — indices, quotes, movers, breadth, macro, status
- `/api/stocks/*` — search, detail, history, filings
- `/api/news/*` — evidence-oriented news feed
- `/api/portfolios/*` — private portfolios, transactions, imports, analytics
- `/api/watchlists/*` — private watchlists and symbols
- `/api/paper/*` — paper account and virtual orders
- `/api/forecast/*` — explainable probabilistic forecast
- `/api/alerts/*` — user alerts
- `/api/admin/*` — administrator and analyst operations

Every response includes `X-Request-ID` and `X-Data-Mode`. The `/api/meta` endpoint
describes the effective provider mode and global feature flags.

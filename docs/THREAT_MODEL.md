# Threat Model

Scope: the Bharat Market Advisor web application, API, background workers and
data stores. Methodology: STRIDE, with assets, trust boundaries and mitigations.

## Assets

- User credentials and sessions; MFA secrets.
- Personal financial data (portfolios, transactions, watchlists, alerts).
- Broker credentials (only when a user opts into live broker integration).
- Data integrity and provenance labelling (DEMO vs LIVE must never be confused).
- Model artifacts and forecast outputs.

## Trust boundaries

1. Browser ↔ reverse proxy (public internet, HTTPS).
2. Proxy ↔ backend API.
3. API ↔ PostgreSQL / Redis.
4. API/worker ↔ external data providers (only when licensed adapters enabled).

## STRIDE

| Category | Threat | Mitigation |
|----------|--------|------------|
| **Spoofing** | Credential stuffing, token theft | Argon2id, rate limiting, short access tokens, refresh rotation with reuse-detection, optional MFA, `SameSite`/`HttpOnly`/`Secure` cookies |
| **Tampering** | Modifying requests, SQL/XSS injection | Parameterized queries, Pydantic validation, React escaping, CSP, signed JWTs |
| **Repudiation** | Denying admin actions | Append-only `audit_logs`; manual data corrections recorded with old/new/reason/admin/evidence/timestamp |
| **Information disclosure** | Leaking other users' data, secrets in logs | Per-user authorization (404 on cross-user), secret redaction in logs, Fernet field encryption, no secrets in source/browser |
| **Denial of service** | Request floods, expensive endpoints | Rate limiting, timeouts, circuit-breaker posture for providers, pagination, Gzip, proxy/WAF in front |
| **Elevation of privilege** | Non-admin hitting admin APIs | RBAC dependencies (`require_admin`/`require_analyst`), server-side role checks, tokens carry roles verified against DB |

## Provider / data-integrity threats

- **Mislabelled data** (showing demo/delayed as live): prevented structurally —
  every datum carries a provenance envelope; the UI renders the mode badge from
  `/api/meta` and per-datum chips; LIVE requires configured licensed credentials.
- **Stale data served as current**: staleness is tracked on provenance; the UI
  shows a warning and the API can refuse to serve critically stale data.
- **Poisoned external feeds**: data-quality validation and duplicate/idempotent
  ingestion; manual admin correction ledger with evidence.

## Key abuse cases & responses

- **Promise of guaranteed returns** — not possible: forecasts are probabilistic,
  carry disclaimers, abstain under low confidence, and personalized advice is
  disabled behind a compliance feature flag.
- **Real-money trade without consent** — execution is disabled by default and
  gated behind explicit opt-in, strong auth, previews, idempotency, audit and a
  kill switch (see COMPLIANCE_CHECKLIST.md).

## Residual risks

- Rate limiter is in-memory per instance; use a shared (Redis) limiter and a WAF
  at scale.
- Fixture data is non-sensitive; when live feeds are enabled, revisit retention
  and redistribution controls.
- Full container image scanning and SAST should be wired into CI before handling
  real user funds or PII at scale.

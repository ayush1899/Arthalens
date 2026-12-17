# Security & Privacy

## Authentication & sessions

- **Password hashing:** Argon2id (`argon2-cffi`) with transparent rehash.
- **Tokens:** short-lived access JWT (15 min) + rotating refresh JWT (14 days).
  Refresh tokens carry a `jti`; each is a server-side session row (hashed, never
  stored raw). Rotation revokes the old token; **reuse of a revoked token
  revokes the whole session family** (theft signal).
- **Cookies:** refresh/access cookies are `HttpOnly`, `SameSite=Lax`, and
  `Secure` in staging/production.
- **MFA:** optional TOTP (`pyotp`); the secret is stored Fernet-encrypted.
- **Email verification & password reset:** single-use, hashed, expiring tokens.

## Authorization

Role-based access control: `admin`, `analyst`, `user`. Admin and analyst
endpoints are guarded by dependencies. Per-user resources (portfolios,
watchlists, alerts, paper accounts) are filtered by `user_id`; cross-user access
returns 404 (existence is not leaked). Covered by `tests/test_permissions.py`.

## Transport & headers

- HTTPS terminates at the reverse proxy / platform (Render provides it).
- Security headers on every response: `X-Content-Type-Options: nosniff`,
  `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`,
  `Content-Security-Policy` (`default-src 'self'`), and HSTS in production.
- Strict CORS allow-list via `BMA_CORS_ORIGINS`; credentials enabled only for
  listed origins.

## Input & injection defences

- **SQL injection:** SQLAlchemy parameterized queries only; no string SQL.
- **XSS:** React escapes by default; CSP restricts sources; no `dangerouslySetInnerHTML`.
- **CSRF:** access token sent as a Bearer header (not ambient); refresh cookie is
  `SameSite`. State-changing endpoints require the Bearer token.
- **SSRF:** the app does not fetch user-supplied URLs server-side. Any future
  outbound fetch must use an allow-list and block private IP ranges.
- **File uploads:** CSV import is size-capped (2 MB), row-capped, parsed with the
  `csv` module (no formula evaluation), and validated field-by-field.
- **Rate limiting:** per-IP sliding window (configurable) on auth and other
  endpoints; put the API behind the proxy/WAF in production.

## Secrets

- All secrets are environment variables; `.env` is git-ignored and
  `.env.example` contains only placeholders.
- Field-level encryption (Fernet) for sensitive stored values (e.g. MFA secret).
- **Never logged:** passwords, tokens, API secrets, broker credentials. The
  structured logger redacts known-sensitive keys and JWT-shaped strings.
- **Broker credentials** are never stored in source or browser storage.

## Privacy & data rights

- **Export:** `GET /api/auth/export` returns the user's own data (no secrets).
- **Deletion:** `DELETE /api/auth/account` deactivates and anonymises the account
  and revokes all sessions.
- **Retention:** configurable; audit logs are append-only.

## Dependency & container scanning

- CI runs a Trivy filesystem scan (HIGH/CRITICAL) for vulnerable dependencies and
  secrets. Container image scanning can be enabled on the built images.
- `pip`/`npm` lockstep pinning keeps builds reproducible.

See `docs/THREAT_MODEL.md` for the STRIDE analysis.

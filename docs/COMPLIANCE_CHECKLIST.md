# Compliance Checklist

This is an engineering checklist, **not legal advice**. Consult qualified Indian
legal/compliance counsel (SEBI regulations, IT Act, DPDP Act) before any public
or commercial launch, and before enabling personalized advice or real trading.

## Framing & claims

- [x] No guaranteed returns anywhere in UI/API/docs.
- [x] No accuracy claims without out-of-sample evidence (metrics shown with
      limitations).
- [x] Forecasts labelled probabilistic research signals, not buy/sell orders.
- [x] Clear separation of (1) general education, (2) model signals, (3)
      personalized advice.
- [x] AI usage disclosed in generated analysis.

## Personalized advice (SEBI)

- [x] Disabled behind the `personalized_advice` feature flag (default **off**).
- [x] Suitability inputs collected (horizon, goal, risk tolerance, loss capacity,
      liquidity, exposure, experience, age range, emergency fund, consent) but
      not acted upon until enabled.
- [ ] Legal review completed and any required SEBI (Investment Adviser /
      Research Analyst) registration obtained — **required before enabling**.

## Real-money trading

Disabled by default. Before enabling, ALL of the following must be true:

- [ ] Supported broker's official API integrated with user-held credentials.
- [ ] Explicit per-user opt-in.
- [ ] Strong authentication (MFA) enforced.
- [ ] Separate execution permission/role.
- [ ] Order preview + charges preview + final confirmation.
- [ ] Idempotency keys on all order requests.
- [ ] Complete, immutable audit logs.
- [ ] Pre-trade risk checks and a global kill switch.
- [ ] Legal and compliance sign-off.
- [x] Credentials never stored in source or browser storage.

## Data & licensing

- [x] No scraping of prohibited sources; no bypassing bot protection/rate limits.
- [x] Exchange/bullion/commodity adapters disabled until licensed.
- [x] Public regulatory sources attributed and linked.
- [x] Provenance + licence classification on every datum.
- [x] Findings recorded in DATA_SOURCES.md / DATA_LICENSING.md.

## Privacy (DPDP-aligned)

- [x] Data export and account deletion endpoints.
- [x] Field encryption for sensitive values; secrets outside the repo.
- [x] Configurable retention; append-only audit trail.
- [ ] Privacy policy, consent records and grievance officer — **before launch**.

## Data integrity

- [x] Demo/delayed/live/synthetic modes cannot be confused (badges + provenance).
- [x] Stale data flagged, never silently served as current.
- [x] Admin correction ledger (old/new/reason/admin/evidence/timestamp).

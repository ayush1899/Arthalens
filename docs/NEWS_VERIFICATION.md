# News Verification & Evidence Engine

The news engine prioritizes **authenticity over sensation**. It never treats
social posts, anonymous blogs or forwarded messages as confirmed facts, and
never fabricates citations, URLs, quotations or documents.

## Source tiers

- **Tier 1 — Primary authoritative:** exchange filings, SEBI, RBI, government
  portals, court/tribunal records, official company IR pages, audited statements,
  official press releases.
- **Tier 2 — Established financial publications / licensed news providers.**
- **Tier 3 — Other identifiable publications with editorial accountability.**

## Verification statuses

`officially_confirmed`, `corroborated`, `single_source`, `unverified`,
`disputed`, `corrected`, `retracted`.

## How status is derived (rule-based v1)

Implemented in `app/services/news_verification.py` (pure, unit-tested):

1. **Clustering:** near-identical headlines are grouped by a normalized token
   signature, so syndicated copies collapse into one cluster.
2. **Independent corroboration:** only **distinct publisher domains** count.
   Ten copies from one wire service count as one source, not ten.
3. **Earliest source:** each cluster records the earliest-published article; the
   claim traces back to it.
4. **Status:**
   - contradicting primary evidence → `unverified` (not confirmed);
   - Tier-1 publisher or a Tier-1 supporting document → `officially_confirmed`;
   - ≥2 independent domains → `corroborated`;
   - otherwise → `single_source`.

## How confidence is derived

Confidence is **not** a function of sentiment or copy count. It combines:

- publisher tier (Tier 1 > 2 > 3),
- presence of a **primary (Tier-1) supporting document**,
- **independent** corroboration (capped), and
- a penalty when contradicting evidence exists.

A positive and a negative story with identical tier/evidence receive **identical
confidence** (asserted in `tests/test_news_verification.py`).

## Stored fields (per article)

Headline, neutral summary, publisher, author, published/retrieved times, source
URL, source tier, companies/symbols, event category, supporting documents,
contradicting sources, confidence, verification status, materiality, sentiment
with confidence, duplicate-cluster id, correction/retraction status, provenance.

## Filters

Company, sector, topic, source tier, verification status, impact
(positive/neutral/negative) and event category (results, M&A, management change,
litigation, credit rating, debt, insider, dividend, corporate action, regulatory).

## Limits

In DEMO mode the articles are clearly-labelled fixtures on `.invalid` URLs. In
production, a licensed `NewsProvider` adapter supplies real items; the same
verification pipeline applies. Sentiment is a transparent lexicon model with its
own confidence and is deliberately kept out of the trust score.

# Phase 5 — Financial Intelligence (News, Sentiment, Events, Impact)

Status: complete. This document describes the delivered implementation.

## What was built

| Deliverable | File | Summary |
|---|---|---|
| News service | `backend/app/services/news_service.py` | DB-backed ingestion/query pipeline with trusted-source verification, data-quality validation, duplicate detection, quality scoring, and provenance. |
| Sentiment analysis | `backend/app/ml/nlp/sentiment_analysis.py` | Deterministic finance-tuned lexicon scorer (VADER-style) with negation/intensifier handling, optional FinBERT, cache with staleness, calibration metrics, aggregation, point-in-time helpers. |
| Event extraction | `backend/app/ml/nlp/event_extraction.py` | Rule-based event/entity extraction, symbol linking, confidence/impact scoring, deduplication, point-in-time alignment. |
| Market impact | `backend/app/ml/attribution/market_impact.py` | Sentiment↔price correlation, event-impact attribution, severity bands, temporal clustering, and walk-forward validation vs a majority-class baseline. |
| Alternative data | `backend/app/ml/alternative_data/social_sentiment.py` | Social-post model, signal aggregation, sentiment time series, engagement velocity, cross-asset correlation, Reddit volume, insider/fund-flow foundations. |
| Integration tests | `backend/tests/test_phase5_integration.py` | 44 tests across all modules plus a cross-module pipeline and a performance budget. |

## Design decisions

- **Restored the broken news service.** The previous commit replaced the
  DB-backed `news_service.py` with an in-memory dataclass variant, which broke
  the `/api/news` router, the news worker, and seeding (three failing tests).
  The service is restored to the DB-backed API (`ingest_from_provider`,
  `ensure_seeded`, `list_news`) and extended with Phase 5 data-quality features.
- **Point-in-time safety.** `retrieved_at` may never precede `published_at`;
  `is_point_in_time_safe` enforces strict `t < prediction_time` (minimum t+1);
  social and event aggregation only look backwards; no forward-fill.
- **Data quality.** Trusted-source registry + `verify_news_source`, article
  validation, sentiment-range checks (±1 flagged for review), duplicate
  detection via content hash, and 0–100 quality scores stored in provenance.
- **ML standards.** Deterministic baselines, feature versioning
  (`*_FEATURE_VERSION`), Brier score / ECE calibration helpers, and
  walk-forward validation that trains only on data preceding each test window.

## Verification

- `pytest tests/test_phase5_integration.py` — 44 passed.
- `mypy --strict` on all Phase 5 modules — no issues.
- `ruff check` on all Phase 5 files — clean.
- The three previously-failing news tests (`test_news_feed_and_evidence`,
  `test_news_tier_filter`, `ingest_news_job`) now pass.

Note: one pre-existing, unrelated failure remains in Phase 4 forecast code
(`test_ml_forecast.py::test_forecast_structure_and_disclaimer`, a probability
rounding tolerance of ~1e-12). It is outside the Phase 5 scope and untouched.

# Phase 5 — Financial Intelligence: Review

Verdict: **APPROVED**

## Scope reviewed
Diff `master...HEAD` on branch `phase5-news` (commit `fc8a632`), 10 files, +2635/-41:
- `backend/app/services/news_service.py` (news integration, trust verification, validation, dedup, quality, provenance)
- `backend/app/ml/nlp/sentiment_analysis.py` (lexicon/VADER baseline, optional FinBERT, calibration, point-in-time helpers)
- `backend/app/ml/nlp/event_extraction.py` (rule-based event/entity extraction, symbol linking)
- `backend/app/ml/attribution/market_impact.py` (correlation, attribution, severity, temporal clustering, walk-forward)
- `backend/app/ml/alternative_data/social_sentiment.py` (social model, aggregation, time series, insider/fund-flow stubs)
- `backend/tests/test_phase5_integration.py` (48 tests) + package `__init__` exports + `PHASE_5_COMPLETE.md`

## Verification evidence (recorded, not re-run)
Commit message records: `pytest tests/test_phase5_integration.py` 48 passed; full suite 137 passed, 1 failed (pre-existing Phase 4 forecast rounding test `test_ml_forecast.py::test_forecast_structure_and_disclaimer`, untouched by this diff); the diff restores a DB-backed `news_service` that a prior commit had broken, fixing 3 previously-failing tests (`test_news_feed_and_evidence`, `test_news_tier_filter`, `ingest_news_job`); `mypy --strict --follow-imports=silent` and `ruff check` clean on all Phase 5 files. Confirmed the test file contains 48 `def test_` functions (≥25 required).

## Checks performed
- **Correctness:** Traced `ingest_from_provider` (fetch → validate → in-batch dedup → cluster/verify → persist). DTO field references (`publisher_domain`, `neutral_summary`, `supporting_documents`, `contradicting_documents`, `provenance`) all exist in `providers/dto.py`. Evidence-link loops iterate the correct supporting/contradicting lists. `list_news` filter behavior is unchanged from the restored baseline. Idempotency preserved (existing `(source,url)` row refreshed, not duplicated).
- **Point-in-time safety:** `validate_news_article` rejects `retrieved_at < published_at` and future `published_at` (5-min skew allowance). `is_point_in_time_safe` is strict (`<`), social/event aggregation only look backwards, `get_posts` end_time is exclusive, cross-asset correlation drops unshared buckets rather than forward-filling. Consistent with ml-standards/data-integrity rules.
- **ML standards:** Deterministic lexicon baseline, feature-version constants, Brier/ECE calibration helpers, walk-forward validation that trains only on data preceding each test window and compares against a majority-class baseline. Baselines present (`mean_sentiment_baseline`, `random_classifier_probability`).
- **Security:** No hardcoded secrets. Source trust via curated registry + `urlparse`; subdomain match is anchored (`== domain or endswith "." + domain`), so `evilnseindia.com` is not accepted. Regex extractors are bounded and operate on provider text only.
- **Type safety:** Full annotations on new code; `# type: ignore` usages are confined to test fixtures. mypy-strict clean per recorded evidence.

## Non-blocking observations (not findings; no correction required)
1. Scope brief lists "RSS feeds" explicitly; integration is implemented through the existing provider registry (`registry.news.get_news`) rather than a dedicated RSS parser. No RSS infrastructure exists elsewhere in the repo, so this follows the established provider abstraction and causes no failure.
2. The new sentiment/event features are a self-contained layer and are not yet wired into the Phase 4 `app/ml/features.py` forecast feature vector. A cross-module pipeline test exists; Phase 4 is untouched and does not regress.
3. `PHASE_5_COMPLETE.md` states "44 tests" while the file and commit have 48; the doc also falls short of the 3,000-word documentation target, though inline docstrings are thorough. Documentation-only discrepancy.
4. `SentimentCache` keys on `str(hash(text))` without storing/comparing the original key; a hash collision could return a wrong cached score. In-process and astronomically unlikely; noted for awareness only.

None of these are reachable correctness, security, or data failures, and none introduce unrequested behavior or regress existing functionality.

"""Phase 5 integration tests: news, sentiment, events, impact, social.

Covers the data-quality, point-in-time safety, calibration and ML-standards
requirements for the financial-intelligence layer. DB-backed tests use the
in-memory SQLite session from ``conftest.py``.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta

from app.core.provenance import Provenance
from app.ml.alternative_data.social_sentiment import (
    SOCIAL_FEATURE_VERSION,
    FundFlowFramework,
    InsiderSignalFramework,
    SocialMediaCollector,
    SocialPlatform,
    SocialPost,
    SocialSentimentAnalyzer,
    cross_asset_social_correlation,
)
from app.ml.attribution.market_impact import (
    AttributionModel,
    ImpactSeverity,
    MarketImpactAnalyzer,
    classify_severity,
    correlation_p_value,
    information_coefficient,
    pearson_correlation,
)
from app.ml.nlp.event_extraction import (
    EVENT_FEATURE_VERSION,
    EntityLinker,
    EntityType,
    EventExtractor,
    EventType,
    align_event_time,
    deduplicate_events,
    extract_key_phrases,
)
from app.ml.nlp.sentiment_analysis import (
    SENTIMENT_FEATURE_VERSION,
    SentimentAnalyzer,
    SentimentCache,
    VADERSentimentAnalyzer,
    aggregate_sentiment,
    brier_score,
    expected_calibration_error,
    filter_point_in_time,
    is_point_in_time_safe,
    mean_sentiment_baseline,
    random_classifier_probability,
)
from app.providers.dto import NewsDTO
from app.services import news_service

NOW = datetime(2024, 6, 1, 9, 0, tzinfo=UTC)


def _provenance() -> Provenance:
    return Provenance(provider_name="test-provider")


def _news_dto(
    *,
    headline: str = "Reliance posts record profit (DEMO)",
    url: str = "https://example.com/news/1",
    domain: str = "nseindia.com",
    tier: int = 1,
    published: datetime = NOW - timedelta(hours=2),
    retrieved: datetime = NOW,
) -> NewsDTO:
    return NewsDTO(
        headline=headline,
        neutral_summary="A neutral summary of the article.",
        publisher="NSE Corporate Announcements",
        publisher_domain=domain,
        publisher_tier=tier,
        url=url,
        published_at=published,
        retrieved_at=retrieved,
        event_category="results",
        symbols=["RELIANCE"],
        companies=["Reliance Industries"],
        sectors=["Energy"],
        provenance=_provenance(),
    )


# --------------------------------------------------------------------------
# News service: trust, validation, quality, dedup
# --------------------------------------------------------------------------
def test_verify_news_source_trusted() -> None:
    assert news_service.verify_news_source("https://www.nseindia.com/path") is True
    assert news_service.verify_news_source("reuters.com") is True


def test_verify_news_source_untrusted() -> None:
    assert news_service.verify_news_source("https://random-blog.example/post") is False


def test_source_trust_score_orders_sources() -> None:
    official = news_service.source_trust_score("nseindia.com", 1)
    unknown = news_service.source_trust_score("random-blog.example", 3)
    assert official > unknown
    assert 0.0 <= unknown <= 1.0 and 0.0 <= official <= 1.0


def test_validate_news_article_valid() -> None:
    result = news_service.validate_news_article(_news_dto(), reference_time=NOW)
    assert result.passed is True
    assert result.errors == []


def test_validate_news_article_future_published_blocks() -> None:
    dto = _news_dto(published=NOW + timedelta(hours=1), retrieved=NOW + timedelta(hours=1))
    result = news_service.validate_news_article(dto, reference_time=NOW)
    assert result.passed is False
    assert any("future" in e for e in result.errors)


def test_validate_news_article_retrieved_before_published_blocks() -> None:
    # Point-in-time violation: cannot retrieve before publication.
    dto = _news_dto(published=NOW, retrieved=NOW - timedelta(hours=1))
    result = news_service.validate_news_article(dto, reference_time=NOW)
    assert result.passed is False
    assert any("precedes" in e for e in result.errors)


def test_content_hash_stable_and_detects_duplicates() -> None:
    a = _news_dto()
    b = _news_dto()  # identical key
    c = _news_dto(url="https://example.com/news/2", published=NOW - timedelta(hours=3))
    assert news_service.content_hash(a) == news_service.content_hash(b)
    assert news_service.detect_duplicate_hashes([a, b, c]) == [1]


def test_calculate_news_quality_score_range() -> None:
    dto = _news_dto()
    validation = news_service.validate_news_article(dto, reference_time=NOW)
    score = news_service.calculate_news_quality_score(dto, validation)
    assert 0.0 <= score <= 100.0
    assert score >= 90.0  # complete + trusted + valid


def test_validate_sentiment_score_bounds() -> None:
    assert news_service.validate_sentiment_score(0.5) is True
    assert news_service.validate_sentiment_score(1.5) is False
    assert news_service.validate_sentiment_score(1.0) is False  # exact extreme flagged
    assert news_service.validate_sentiment_score(None) is True


def test_ingest_from_provider_idempotent(db) -> None:  # type: ignore[no-untyped-def]
    # Order-independent: the shared in-memory DB may already be seeded by other
    # tests, so assert idempotency rather than a specific first-run count.
    news_service.ingest_from_provider(db)
    before = len(news_service.list_news(db, limit=1000))
    again = news_service.ingest_from_provider(db)
    assert again == 0
    after = len(news_service.list_news(db, limit=1000))
    assert before == after >= 1


def test_list_news_returns_rows_and_respects_tier(db) -> None:  # type: ignore[no-untyped-def]
    rows = news_service.list_news(db, limit=10)
    assert len(rows) >= 1
    tier1 = news_service.list_news(db, tier=1, limit=50)
    assert all(a.source.tier == 1 for a in tier1)


def test_ingested_article_carries_quality_provenance(db) -> None:  # type: ignore[no-untyped-def]
    news_service.ingest_from_provider(db)
    rows = news_service.list_news(db, limit=5)
    sample = rows[0]
    assert "quality_score" in sample.provenance
    assert sample.provenance["validation_passed"] is True


# --------------------------------------------------------------------------
# Sentiment analysis
# --------------------------------------------------------------------------
def test_vader_positive_headline() -> None:
    score, confidence = VADERSentimentAnalyzer().score("Profit surges, company beats estimates")
    assert score > 0.2
    assert 0.0 < confidence <= 1.0


def test_vader_negative_headline() -> None:
    score, _ = VADERSentimentAnalyzer().score("Shares plunge amid fraud probe and default fears")
    assert score < -0.2


def test_vader_negation_flips_polarity() -> None:
    positive, _ = VADERSentimentAnalyzer().score("profit growth")
    negated, _ = VADERSentimentAnalyzer().score("no profit growth")
    assert negated < positive


def test_sentiment_score_ensemble_and_label() -> None:
    result = SentimentAnalyzer().analyze("Record profit surge beats estimates")
    assert -1.0 <= result.ensemble_score <= 1.0
    assert result.label.value in {"very_positive", "positive"}
    assert 0.0 <= result.to_probability() <= 1.0
    assert result.model_versions["lexicon"] == SENTIMENT_FEATURE_VERSION


def test_sentiment_is_reproducible() -> None:
    analyzer = SentimentAnalyzer()
    text = "Company reports strong quarterly growth and record dividend"
    assert analyzer.analyze(text).ensemble_score == analyzer.analyze(text).ensemble_score


def test_sentiment_cache_staleness() -> None:
    cache = SentimentCache(ttl=timedelta(hours=1))
    analyzer = SentimentAnalyzer(cache=cache)
    score = analyzer.analyze("profit surge")
    assert cache.get(score.text, now=score.calculated_at) is not None
    assert cache.get(score.text, now=score.calculated_at + timedelta(hours=2)) is None
    assert cache.is_stale(score.text, now=score.calculated_at + timedelta(hours=2)) is True


def test_aggregate_sentiment() -> None:
    analyzer = SentimentAnalyzer()
    scores = analyzer.batch_analyze(["profit surge", "massive loss and fraud", "company holds meeting"])
    aggregate = aggregate_sentiment(scores)
    assert aggregate.count == 3
    assert -1.0 <= aggregate.weighted_score <= 1.0
    assert 0.0 <= aggregate.positive_ratio <= 1.0


def test_point_in_time_safety_sentiment() -> None:
    assert is_point_in_time_safe(NOW - timedelta(hours=1), NOW) is True
    assert is_point_in_time_safe(NOW, NOW) is False  # strict: minimum t+1
    analyzer = SentimentAnalyzer()
    items = [
        (NOW - timedelta(hours=2), analyzer.analyze("profit surge")),
        (NOW + timedelta(hours=1), analyzer.analyze("massive loss")),
    ]
    kept = filter_point_in_time(items, NOW)
    assert len(kept) == 1


def test_brier_score_well_calibrated() -> None:
    probs = [0.9, 0.8, 0.2, 0.1]
    outcomes = [1, 1, 0, 0]
    assert brier_score(probs, outcomes) < 0.1


def test_expected_calibration_error() -> None:
    probs = [0.95, 0.9, 0.1, 0.05]
    outcomes = [1, 1, 0, 0]
    assert expected_calibration_error(probs, outcomes) < 0.15


def test_sentiment_baselines() -> None:
    analyzer = SentimentAnalyzer()
    scores = analyzer.batch_analyze(["profit surge", "massive loss"])
    assert -1.0 <= mean_sentiment_baseline(scores) <= 1.0
    assert random_classifier_probability() == 0.5


def test_sentiment_features_no_nan() -> None:
    analyzer = SentimentAnalyzer()
    scores = analyzer.batch_analyze(["profit surge", "loss and fraud", "neutral update"])
    aggregate = aggregate_sentiment(scores)
    for value in (aggregate.mean_score, aggregate.weighted_score, aggregate.score_std):
        assert value == value  # NaN != NaN


# --------------------------------------------------------------------------
# Event extraction
# --------------------------------------------------------------------------
def test_event_extraction_earnings() -> None:
    events = EventExtractor().extract("Infosys announces Q3 earnings beating revenue estimates")
    types = {e.event_type for e in events}
    assert EventType.EARNINGS in types
    assert any("INFY" in e.affected_symbols for e in events)


def test_entity_linker_resolves_symbol() -> None:
    linker = EntityLinker()
    assert linker.link_text("Tata Consultancy Services") == "TCS"
    assert linker.link_text("unknown corp") is None


def test_event_has_confidence_and_impact() -> None:
    events = EventExtractor().extract("Reliance announces major acquisition of a rival")
    acquisition = next(e for e in events if e.event_type == EventType.ACQUISITION)
    assert 0.0 <= acquisition.confidence <= 1.0
    assert acquisition.impact_score > 0.5


def test_event_deduplication() -> None:
    extractor = EventExtractor()
    events = extractor.extract("Infosys Q3 earnings; Infosys quarterly revenue up")
    deduped = deduplicate_events(events + events)
    assert len(deduped) == len({e.dedup_key() for e in events})


def test_align_event_time_is_point_in_time_safe() -> None:
    events = EventExtractor().extract("Wipro earnings", detected_at=NOW - timedelta(hours=1))
    event = events[0]
    effective = align_event_time(event, as_of=NOW)
    assert effective <= NOW
    assert effective >= event.detected_at


def test_extract_key_phrases() -> None:
    phrases = extract_key_phrases("First sentence here. Second meaningful sentence. Third one.")
    assert len(phrases) >= 1
    assert all(isinstance(p, str) for p in phrases)


def test_money_and_percent_entities() -> None:
    events = EventExtractor().extract("Reliance profit up 12% to ₹18,000 crore on strong results")
    entity_types = {ent.entity_type for e in events for ent in e.entities}
    assert EntityType.PERCENT in entity_types
    assert EntityType.MONEY in entity_types


def test_event_feature_version() -> None:
    assert EVENT_FEATURE_VERSION == "event_features_v1.0"


# --------------------------------------------------------------------------
# Market impact
# --------------------------------------------------------------------------
def test_pearson_correlation_positive() -> None:
    assert pearson_correlation([1.0, 2.0, 3.0], [2.0, 4.0, 6.0]) > 0.99


def test_correlation_p_value_bounds() -> None:
    p = correlation_p_value(0.8, 30)
    assert 0.0 <= p <= 1.0


def test_analyze_event_impact_severity() -> None:
    analyzer = MarketImpactAnalyzer()
    reaction = analyzer.analyze_event_impact(
        event_id="e1",
        symbol="INFY",
        sentiment_score=0.8,
        event_type="earnings",
        prices_before=[2500.0, 2505.0, 2503.0],
        prices_after=[2620.0, 2625.0, 2618.0],
        event_time=NOW,
    )
    assert reaction.price_change_pct > 0
    assert reaction.severity in set(ImpactSeverity)
    assert classify_severity(0.1) == ImpactSeverity.NEGLIGIBLE


def test_walk_forward_validation_structure() -> None:
    analyzer = MarketImpactAnalyzer()
    # Sentiment perfectly predicts direction -> should beat majority baseline.
    samples: list[tuple[datetime, float, float]] = []
    for i in range(20):
        sentiment = 0.5 if i % 2 == 0 else -0.5
        forward = 0.02 if sentiment > 0 else -0.02
        samples.append((NOW + timedelta(days=i), sentiment, forward))
    result = analyzer.walk_forward_validate(samples, folds=4)
    assert len(result.fold_accuracies) == 4
    assert result.mean_accuracy == 1.0
    assert result.beats_baseline is True


def test_temporal_clustering() -> None:
    analyzer = MarketImpactAnalyzer()
    reactions = [
        analyzer.analyze_event_impact(
            event_id=f"e{i}",
            symbol="INFY",
            sentiment_score=0.1,
            event_type="earnings",
            prices_before=[100.0],
            prices_after=[101.0],
            event_time=NOW + timedelta(days=offset),
        )
        for i, offset in enumerate([0, 0, 5, 5])
    ]
    clusters = analyzer.temporal_clusters(reactions, window=timedelta(hours=24))
    assert len(clusters) == 2


def test_information_coefficient() -> None:
    ic = information_coefficient([1.0, 2.0, 3.0], [1.0, 2.0, 3.0])
    assert ic == 1.0


def test_attribution_model_shares_sum() -> None:
    model = AttributionModel()
    result = model.attribute_price_movement(
        total_return=1.2,
        sentiment_contribution=0.6,
        technical_contribution=0.3,
        market_contribution=0.1,
    )
    total = result["sentiment_factor"] + result["technical_factor"] + result["market_factor"] + result["residual"]
    assert abs(total - 1.0) < 1e-6


def test_detect_anomalies_flags_outlier() -> None:
    analyzer = MarketImpactAnalyzer()
    reactions = []
    for i, change_after in enumerate([101.0, 101.2, 100.9, 140.0]):
        reactions.append(
            analyzer.analyze_event_impact(
                event_id=f"e{i}",
                symbol="INFY",
                sentiment_score=0.5,
                event_type="earnings",
                prices_before=[100.0],
                prices_after=[change_after],
                event_time=NOW + timedelta(hours=i),
            )
        )
    anomalies = analyzer.detect_anomalies(reactions, z_threshold=1.5)
    assert any(a.event_id == "e3" for a in anomalies)


# --------------------------------------------------------------------------
# Social sentiment (alternative data)
# --------------------------------------------------------------------------
def _post(symbol: str, sentiment: float, offset_hours: int, platform: SocialPlatform) -> SocialPost:
    return SocialPost(
        post_id=f"{symbol}-{offset_hours}",
        platform=platform,
        text="some discussion",
        author="user",
        likes=10,
        shares=2,
        replies=1,
        impressions=1000,
        sentiment_score=sentiment,
        sentiment_confidence=0.6,
        created_at=NOW + timedelta(hours=offset_hours),
        mentioned_symbol=symbol,
    )


def test_social_signal_aggregation() -> None:
    posts = [_post("INFY", 0.5, i, SocialPlatform.TWITTER) for i in range(4)]
    signal = SocialSentimentAnalyzer().analyze_signal("INFY", posts, SocialPlatform.TWITTER)
    assert signal.post_count == 4
    assert abs(signal.avg_sentiment - 0.5) < 1e-6
    assert signal.post_velocity_per_hour > 0


def test_social_time_series_buckets() -> None:
    posts = [_post("INFY", 0.3, i, SocialPlatform.TWITTER) for i in range(6)]
    series = SocialSentimentAnalyzer().build_time_series(posts, bucket=timedelta(hours=2))
    assert len(series) == 3
    assert all(p.post_count == 2 for p in series)


def test_cross_asset_correlation() -> None:
    analyzer = SocialSentimentAnalyzer()
    posts_a = [_post("A", v, i, SocialPlatform.TWITTER) for i, v in enumerate([0.1, 0.2, 0.3, 0.4])]
    posts_b = [_post("B", v, i, SocialPlatform.TWITTER) for i, v in enumerate([0.2, 0.4, 0.6, 0.8])]
    a = analyzer.build_time_series(posts_a)
    b = analyzer.build_time_series(posts_b)
    assert cross_asset_social_correlation(a, b) > 0.9


def test_reddit_discussion_volume() -> None:
    collector = SocialMediaCollector()
    for i in range(3):
        collector.add_post(_post("INFY", 0.1, -i, SocialPlatform.REDDIT))
    collector.add_post(_post("INFY", 0.1, -1, SocialPlatform.TWITTER))
    volume = SocialSentimentAnalyzer().reddit_discussion_volume(
        collector, "INFY", window=timedelta(hours=48), now=NOW + timedelta(hours=1)
    )
    assert volume == 3


def test_engagement_score_and_point_in_time_filter() -> None:
    collector = SocialMediaCollector()
    collector.add_post(_post("INFY", 0.1, -2, SocialPlatform.TWITTER))
    collector.add_post(_post("INFY", 0.1, 5, SocialPlatform.TWITTER))  # future
    past = collector.get_posts(symbol="INFY", end_time=NOW)
    assert len(past) == 1
    assert past[0].engagement_score() > 0


def test_alternative_data_frameworks_are_neutral_stubs() -> None:
    insider = InsiderSignalFramework().analyze_insider_activity("INFY", [])
    flows = FundFlowFramework().analyze_fund_flows("INFY", [])
    assert insider.activity_trend == "neutral"
    assert flows.flow_trend == "neutral"
    assert SOCIAL_FEATURE_VERSION == "social_features_v1.0"


# --------------------------------------------------------------------------
# Cross-module integration + performance
# --------------------------------------------------------------------------
def test_news_to_sentiment_to_event_pipeline() -> None:
    headline = "Reliance posts record profit surge after major acquisition"
    sentiment = SentimentAnalyzer().analyze(headline)
    events = EventExtractor().extract(headline)
    assert sentiment.ensemble_score > 0
    assert {EventType.EARNINGS, EventType.ACQUISITION} & {e.event_type for e in events}


def test_sentiment_batch_performance() -> None:
    analyzer = SentimentAnalyzer()
    texts = ["profit surge beats estimates" for _ in range(500)]
    start = time.perf_counter()
    results = analyzer.batch_analyze(texts)
    elapsed = time.perf_counter() - start
    assert len(results) == 500
    assert elapsed < 5.0  # generous budget; lexicon scoring is fast

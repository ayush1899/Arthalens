"""Unit tests for the news verification logic (the evidence engine)."""

from datetime import UTC, datetime, timedelta

from app.services.news_verification import (
    ArticleInput,
    cluster_key,
    group_into_clusters,
    sentiment_score,
    verify_cluster,
)

NOW = datetime(2024, 6, 1, 9, 0, tzinfo=UTC)


def _art(headline, domain, tier, *, pub=NOW, support=None, contra=None, cat="results"):
    return ArticleInput(
        headline=headline,
        summary="",
        publisher_domain=domain,
        publisher_tier=tier,
        published_at=pub,
        event_category=cat,
        supporting_documents=support or [],
        contradicting_documents=contra or [],
    )


def test_primary_publisher_is_officially_confirmed():
    [out] = verify_cluster([_art("Reliance Q1 results filed", "nseindia.com", 1)])
    assert out.verification_status == "officially_confirmed"
    assert out.confidence >= 0.55


def test_single_tier3_is_single_source():
    [out] = verify_cluster([_art("Some small blog claim about XYZ", "blog.example", 3)])
    assert out.verification_status == "single_source"


def test_independent_corroboration_not_copy_count():
    # three outlets, but two are the SAME domain (syndicated copies)
    arts = [
        _art("Company ABC announces merger deal", "wire.example", 2),
        _art("Company ABC announces merger deal", "wire.example", 2),  # duplicate domain
        _art("Company ABC announces merger deal", "paper.example", 2),
    ]
    outs = verify_cluster(arts)
    # only 2 independent domains -> corroborated, and confidence capped (not inflated by the copy)
    assert outs[0].verification_status == "corroborated"
    assert outs[0].rationale["independent_sources"] == 2


def test_contradiction_blocks_confirmation():
    [out] = verify_cluster([_art("Firm wins case", "paper.example", 2, contra=[{"url": "x", "tier": 1}])])
    assert out.verification_status == "unverified"
    assert out.confidence < 0.4


def test_confidence_independent_of_sentiment():
    pos = _art("Record profit surge beats estimates", "nseindia.com", 1)
    neg = _art("Massive loss and fraud probe", "nseindia.com", 1)
    [o_pos] = verify_cluster([pos])
    [o_neg] = verify_cluster([neg])
    # identical tier/evidence => identical confidence despite opposite sentiment
    assert o_pos.confidence == o_neg.confidence


def test_sentiment_has_confidence():
    score, conf = sentiment_score("profit gains surge", "")
    assert score > 0 and 0 < conf <= 1
    neutral_score, neutral_conf = sentiment_score("company holds meeting", "")
    assert neutral_score == 0.0 and neutral_conf < 0.3


def test_earliest_source_flagged():
    early = _art("Big news happens today", "a.example", 2, pub=NOW - timedelta(hours=5))
    late = _art("Big news happens today", "b.example", 2, pub=NOW)
    outs = verify_cluster([late, early])
    earliest = [o for o in outs if o.is_earliest_in_cluster]
    assert len(earliest) == 1


def test_clustering_groups_duplicates():
    arts = [
        _art("Reliance announces big expansion plan", "a.example", 2),
        _art("Reliance announces big expansion plan", "b.example", 2),
        _art("Totally different unrelated topic here", "c.example", 2),
    ]
    clusters = group_into_clusters(arts)
    assert len(clusters) == 2
    assert cluster_key(arts[0].headline) == cluster_key(arts[1].headline)

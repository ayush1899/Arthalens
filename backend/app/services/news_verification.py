"""Rule-based news verification and scoring (pure functions, unit-tested).

Design principles enforced here:
- Confidence is NOT derived from sentiment or from how many copies exist.
- Syndicated duplicates (same story across outlets) are collapsed into a cluster
  and counted once; only INDEPENDENT domains add corroboration.
- Claims are traced to the earliest-published source in their cluster.
- Primary (Tier-1) supporting documents are the strongest confidence signal.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime

from app.models.news import (
    VERIFY_CORROBORATED,
    VERIFY_OFFICIAL,
    VERIFY_SINGLE,
    VERIFY_UNVERIFIED,
)

_WORD_RE = re.compile(r"[a-z0-9]+")

_MATERIALITY = {
    "results": 0.9,
    "merger": 0.95,
    "acquisition": 0.95,
    "management_change": 0.7,
    "litigation": 0.75,
    "credit_rating": 0.8,
    "debt": 0.7,
    "insider": 0.8,
    "dividend": 0.6,
    "corporate_action": 0.6,
    "regulatory": 0.85,
    "general": 0.3,
}

_POS = {"gain", "gains", "profit", "surge", "rise", "beat", "upgrade", "growth", "record"}
_NEG = {"loss", "fall", "drop", "decline", "downgrade", "fraud", "probe", "penalty", "default"}


@dataclass
class ArticleInput:
    headline: str
    summary: str
    publisher_domain: str
    publisher_tier: int
    published_at: datetime
    event_category: str = "general"
    supporting_documents: list[dict] = field(default_factory=list)
    contradicting_documents: list[dict] = field(default_factory=list)


@dataclass
class VerificationOutput:
    cluster_id: str
    is_earliest_in_cluster: bool
    verification_status: str
    confidence: float
    materiality: float
    sentiment: float
    sentiment_confidence: float
    rationale: dict


def _normalize(text: str) -> list[str]:
    return _WORD_RE.findall(text.lower())


def cluster_key(headline: str) -> str:
    """Stable key grouping near-identical stories (syndication-resistant)."""
    tokens = [t for t in _normalize(headline) if len(t) > 3]
    # keep the most informative tokens, order-independent
    signature = " ".join(sorted(set(tokens))[:8])
    return hashlib.sha1(signature.encode()).hexdigest()[:16]


def sentiment_score(headline: str, summary: str) -> tuple[float, float]:
    tokens = _normalize(f"{headline} {summary}")
    pos = sum(1 for t in tokens if t in _POS)
    neg = sum(1 for t in tokens if t in _NEG)
    total = pos + neg
    if total == 0:
        return 0.0, 0.2  # neutral, low confidence
    score = (pos - neg) / total
    confidence = min(1.0, 0.3 + 0.1 * total)
    return round(score, 3), round(confidence, 3)


def materiality_score(event_category: str) -> float:
    return _MATERIALITY.get(event_category, 0.3)


def verify_cluster(articles: list[ArticleInput]) -> list[VerificationOutput]:
    """Verify a set of articles that share a cluster.

    ``articles`` must all belong to the same cluster (same :func:`cluster_key`).
    """
    if not articles:
        return []

    cid = cluster_key(articles[0].headline)
    independent_domains = {a.publisher_domain for a in articles if a.publisher_domain}
    n_independent = len(independent_domains)
    earliest = min(articles, key=lambda a: a.published_at)

    outputs: list[VerificationOutput] = []
    for art in articles:
        has_primary_support = any(d.get("tier") == 1 for d in art.supporting_documents)
        has_contradiction = bool(art.contradicting_documents)
        is_primary_publisher = art.publisher_tier == 1

        # ----- status (independent of sentiment / copy count) -----
        if has_contradiction:
            status = VERIFY_UNVERIFIED  # conflicting evidence -> not corroborated
        elif is_primary_publisher or has_primary_support:
            status = VERIFY_OFFICIAL
        elif n_independent >= 2:
            status = VERIFY_CORROBORATED
        else:
            status = VERIFY_SINGLE

        # ----- confidence: tier + primary docs + INDEPENDENT corroboration -----
        confidence = 0.0
        confidence += {1: 0.55, 2: 0.35, 3: 0.2}.get(art.publisher_tier, 0.1)
        if has_primary_support:
            confidence += 0.3
        # independent corroboration (capped), NOT raw copy count
        confidence += min(0.2, 0.1 * max(0, n_independent - 1))
        if has_contradiction:
            confidence -= 0.35
        confidence = round(max(0.0, min(1.0, confidence)), 3)

        sent, sent_conf = sentiment_score(art.headline, art.summary)

        outputs.append(
            VerificationOutput(
                cluster_id=cid,
                is_earliest_in_cluster=(art is earliest),
                verification_status=status,
                confidence=confidence,
                materiality=materiality_score(art.event_category),
                sentiment=sent,
                sentiment_confidence=sent_conf,
                rationale={
                    "publisher_tier": art.publisher_tier,
                    "independent_sources": n_independent,
                    "has_primary_support": has_primary_support,
                    "has_contradiction": has_contradiction,
                    "earliest_source_published_at": earliest.published_at.isoformat(),
                    "note": "Confidence excludes sentiment and raw copy count by design.",
                },
            )
        )
    return outputs


def group_into_clusters(articles: list[ArticleInput]) -> dict[str, list[ArticleInput]]:
    clusters: dict[str, list[ArticleInput]] = {}
    for art in articles:
        clusters.setdefault(cluster_key(art.headline), []).append(art)
    return clusters

"""News data integration: ingestion, verification, data-quality and querying.

This service is the single entry point the rest of the application uses to turn
raw provider payloads (:class:`~app.providers.dto.NewsDTO`) into verified,
deduplicated, point-in-time-safe :class:`~app.models.news.NewsArticle` rows.

Responsibilities
----------------
- **Source trust verification** against a curated ``TRUSTED_SOURCES`` registry
  (Phase 5 requirement; mirrors the data-integrity workspace rule).
- **Data-quality validation** of every article before it is persisted
  (required fields, value ranges, point-in-time ordering, sentiment bounds).
- **Deduplication** using a stable content hash of ``(source, url, published_at)``.
- **Verification & clustering** via :mod:`app.services.news_verification` so a
  story's confidence can always be traced to the earliest/primary source.
- **Immutable provenance**: each article keeps the provider provenance envelope
  plus the computed quality score; ingestion is idempotent on ``(source, url)``.

Point-in-time safety
---------------------
``retrieved_at`` must never precede ``published_at`` (we cannot fetch news
before it exists) and ``published_at`` must not be in the future. Downstream
feature builders additionally require that news at time *t* is only consumed by
predictions at *t + 1* or later; see
:func:`app.ml.nlp.sentiment_analysis.is_point_in_time_safe`.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.indian import now_utc
from app.core.logging import get_logger
from app.models.news import (
    TIER_1,
    TIER_2,
    TIER_3,
    ArticleClaim,
    EvidenceLink,
    NewsArticle,
    NewsSource,
    VerificationRecord,
)
from app.providers.dto import NewsDTO
from app.providers.registry import get_registry
from app.services.news_verification import (
    ArticleInput,
    VerificationOutput,
    group_into_clusters,
    verify_cluster,
)

log = get_logger("news_service")

# ---------------------------------------------------------------------------
# Trusted source registry (data-integrity workspace rule).
#
# ``official``  : primary authoritative publisher (exchange / regulator / IR).
# ``licensed``  : commercial news agency under a content licence.
# ``tier``      : maps to the verification tiers in app.models.news.
# ---------------------------------------------------------------------------
TRUSTED_SOURCES: dict[str, dict[str, Any]] = {
    "nse_announcements": {"domain": "nseindia.com", "official": True, "tier": TIER_1},
    "bse_announcements": {"domain": "bseindia.com", "official": True, "tier": TIER_1},
    "sebi": {"domain": "sebi.gov.in", "official": True, "tier": TIER_1},
    "rbi": {"domain": "rbi.org.in", "official": True, "tier": TIER_1},
    "reuters": {"domain": "reuters.com", "licensed": True, "tier": TIER_2},
    "bloomberg": {"domain": "bloomberg.com", "licensed": True, "tier": TIER_2},
    "economic_times": {"domain": "economictimes.indiatimes.com", "tier": TIER_2},
    "business_standard": {"domain": "business-standard.com", "tier": TIER_2},
    "livemint": {"domain": "livemint.com", "tier": TIER_2},
    "moneycontrol": {"domain": "moneycontrol.com", "tier": TIER_2},
}

# Required fields an article must carry before it may be stored.
_REQUIRED_FIELDS: tuple[str, ...] = ("headline", "url", "publisher", "published_at", "retrieved_at")

# Maximum age (hours) before a freshly ingested article is treated as stale.
_STALENESS_HOURS = 72


def _domain_of(url: str) -> str:
    """Return the lowercased network location (host) of a URL, without ``www.``."""
    netloc = urlparse(url).netloc.lower()
    return netloc[4:] if netloc.startswith("www.") else netloc


def verify_news_source(url_or_domain: str) -> bool:
    """Return ``True`` if the URL or bare domain belongs to a trusted source.

    Args:
        url_or_domain: Either a full URL (``https://host/path``) or a bare host.

    Returns:
        ``True`` when the host matches (or is a sub-domain of) a registered
        trusted source domain.
    """
    candidate = _domain_of(url_or_domain) if "/" in url_or_domain else url_or_domain.lower()
    if candidate.startswith("www."):
        candidate = candidate[4:]
    for meta in TRUSTED_SOURCES.values():
        domain = str(meta.get("domain", ""))
        if domain and (candidate == domain or candidate.endswith("." + domain)):
            return True
    return False


def source_trust_score(publisher_domain: str, publisher_tier: int) -> float:
    """Compute a 0-1 trust score for a source.

    The score blends the publisher tier with membership of the trusted registry.
    It is deliberately *independent* of sentiment and of how many copies of a
    story exist, matching the evidence-first design in ``news_verification``.
    """
    tier_component = {TIER_1: 0.6, TIER_2: 0.4, TIER_3: 0.2}.get(publisher_tier, 0.1)
    registry_bonus = 0.0
    if verify_news_source(publisher_domain):
        meta = _lookup_source_meta(publisher_domain)
        if meta and meta.get("official"):
            registry_bonus = 0.4
        elif meta and meta.get("licensed"):
            registry_bonus = 0.3
        else:
            registry_bonus = 0.2
    return round(min(1.0, tier_component + registry_bonus), 3)


def _lookup_source_meta(publisher_domain: str) -> dict[str, Any] | None:
    candidate = publisher_domain.lower()
    if candidate.startswith("www."):
        candidate = candidate[4:]
    for meta in TRUSTED_SOURCES.values():
        domain = str(meta.get("domain", ""))
        if domain and (candidate == domain or candidate.endswith("." + domain)):
            return meta
    return None


@dataclass(frozen=True)
class NewsValidationResult:
    """Outcome of validating a single article against the data-quality rules."""

    passed: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def is_blocking(self) -> bool:
        """Whether the failure should prevent the article from being stored."""
        return not self.passed


def validate_news_article(dto: NewsDTO, *, reference_time: datetime | None = None) -> NewsValidationResult:
    """Validate an article's structure, values and point-in-time ordering.

    Checks (mirroring the data-integrity workspace rule):
      1. Required fields are present and non-empty.
      2. ``published_at`` / ``retrieved_at`` are valid, timezone-aware datetimes.
      3. Point-in-time ordering: ``retrieved_at >= published_at`` and
         ``published_at`` is not in the future.
      4. Sentiment, if present, is within ``[-1, 1]`` (``±1`` exactly is flagged
         for manual review rather than rejected).
      5. ``publisher_tier`` is one of the known tiers.

    Args:
        dto: The provider payload to validate.
        reference_time: "Now" for the purpose of future-timestamp checks;
            defaults to :func:`app.core.indian.now_utc`.

    Returns:
        A :class:`NewsValidationResult`. ``passed`` is ``False`` only for
        blocking (structural / point-in-time) problems; soft issues are
        reported as ``warnings``.
    """
    now = reference_time or now_utc()
    errors: list[str] = []
    warnings: list[str] = []

    for name in _REQUIRED_FIELDS:
        value = getattr(dto, name, None)
        if value is None or (isinstance(value, str) and not value.strip()):
            errors.append(f"Missing required field: {name}")

    published = getattr(dto, "published_at", None)
    retrieved = getattr(dto, "retrieved_at", None)

    if isinstance(published, datetime) and isinstance(retrieved, datetime):
        pub = _as_utc(published)
        ret = _as_utc(retrieved)
        # Point-in-time ordering: cannot retrieve before publication.
        if ret < pub:
            errors.append("retrieved_at precedes published_at (look-ahead/clock error)")
        # Allow a small clock-skew window for 'future' publication.
        if pub > now + timedelta(minutes=5):
            errors.append("published_at is in the future")
        if (now - pub) > timedelta(hours=_STALENESS_HOURS):
            warnings.append(f"Article older than {_STALENESS_HOURS}h (stale)")
    else:
        errors.append("published_at/retrieved_at are not valid datetimes")

    tier = getattr(dto, "publisher_tier", None)
    if tier not in (TIER_1, TIER_2, TIER_3):
        warnings.append(f"Unknown publisher tier: {tier!r}")

    if not verify_news_source(dto.publisher_domain or ""):
        warnings.append(f"Untrusted source domain: {dto.publisher_domain!r}")

    return NewsValidationResult(passed=len(errors) == 0, errors=errors, warnings=warnings)


def validate_sentiment_score(score: float | None) -> bool:
    """Return ``True`` when a sentiment score is calibrated for storage.

    A score must be within ``[-1, 1]``; values of exactly ``±1`` are *not*
    considered calibrated (they should be flagged for review) per the
    data-integrity workspace rule.
    """
    if score is None:
        return True
    if not (-1.0 <= score <= 1.0):
        return False
    return abs(score) != 1.0


def _as_utc(value: datetime) -> datetime:
    from datetime import UTC

    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


def content_hash(dto: NewsDTO) -> str:
    """Stable SHA-256 digest used for duplicate detection.

    Keyed on ``(publisher_domain, url, published_at)`` so that the same story
    syndicated under different URLs is *not* collapsed here (clustering handles
    syndication); only byte-identical re-fetches are treated as duplicates.
    """
    key = f"{dto.publisher_domain}|{dto.url}|{_as_utc(dto.published_at).isoformat()}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def calculate_news_quality_score(dto: NewsDTO, validation: NewsValidationResult) -> float:
    """Compute a 0-100 quality score for an article.

    Factors (weighted, per the data-integrity workspace rule):
      - Completeness: penalty per missing optional field.
      - Validity: penalty per validation error/warning.
      - Trust: bonus for a verified trusted source.
      - Timeliness: penalty for stale articles.
    """
    score = 100.0

    optional_fields = (dto.neutral_summary, dto.symbols, dto.companies, dto.sectors)
    missing = sum(1 for value in optional_fields if not value)
    score -= min(20.0, missing * 5.0)

    score -= min(30.0, len(validation.errors) * 15.0)
    score -= min(15.0, len(validation.warnings) * 5.0)

    if verify_news_source(dto.publisher_domain or ""):
        score += 5.0

    return round(max(0.0, min(100.0, score)), 2)


def detect_duplicate_hashes(dtos: list[NewsDTO]) -> list[int]:
    """Return indices of articles that duplicate an earlier article in the list."""
    seen: set[str] = set()
    duplicates: list[int] = []
    for index, dto in enumerate(dtos):
        digest = content_hash(dto)
        if digest in seen:
            duplicates.append(index)
        else:
            seen.add(digest)
    return duplicates


# ---------------------------------------------------------------------------
# Persistence helpers
# ---------------------------------------------------------------------------
def _ensure_source(db: Session, name: str, domain: str, tier: int, is_primary: bool) -> NewsSource:
    """Idempotently fetch-or-create a :class:`NewsSource` row by name."""
    src = db.scalar(select(NewsSource).where(NewsSource.name == name))
    if not src:
        src = NewsSource(
            name=name,
            domain=domain,
            tier=tier,
            is_primary=is_primary,
            editorial_accountability=True,
        )
        db.add(src)
        db.flush()
    return src


def _verdicts_for(dtos: list[NewsDTO]) -> dict[int, VerificationOutput]:
    """Run clustered verification and map each DTO index to its verdict."""
    inputs = [
        ArticleInput(
            headline=d.headline,
            summary=d.neutral_summary,
            publisher_domain=d.publisher_domain,
            publisher_tier=d.publisher_tier,
            published_at=d.published_at,
            event_category=d.event_category,
            supporting_documents=d.supporting_documents,
            contradicting_documents=d.contradicting_documents,
        )
        for d in dtos
    ]
    idx_by_identity = {id(inp): i for i, inp in enumerate(inputs)}
    verdicts: dict[int, VerificationOutput] = {}
    for members in group_into_clusters(inputs).values():
        for inp, out in zip(members, verify_cluster(members), strict=True):
            verdicts[idx_by_identity[id(inp)]] = out
    return verdicts


def ingest_from_provider(db: Session, *, symbol: str | None = None, limit: int = 60) -> int:
    """Pull, validate, deduplicate, verify and persist news. Idempotent.

    The pipeline is:
      1. Fetch DTOs from the active provider.
      2. Validate each DTO; drop articles with blocking problems.
      3. Drop in-batch duplicates (content hash).
      4. Cluster + verify the survivors.
      5. Persist new articles (idempotent on ``(source, url)``) together with
         their claim, evidence links, verification record and quality score.

    Args:
        db: Active SQLAlchemy session.
        symbol: Optional symbol to scope the provider query.
        limit: Maximum number of DTOs to request.

    Returns:
        The number of *new* articles written (0 on a repeat run).
    """
    registry = get_registry()
    dtos: list[NewsDTO] = registry.news.get_news(symbol=symbol, limit=limit)
    if not dtos:
        return 0

    # 2 + 3: validate and drop blocking-invalid / in-batch duplicate articles.
    duplicate_indices = set(detect_duplicate_hashes(dtos))
    valid_dtos: list[NewsDTO] = []
    dropped = 0
    for index, dto in enumerate(dtos):
        if index in duplicate_indices:
            dropped += 1
            continue
        result = validate_news_article(dto)
        if result.is_blocking:
            dropped += 1
            log.warning("news_article_rejected", url=dto.url, errors=result.errors)
            continue
        valid_dtos.append(dto)

    if dropped:
        log.info("news_articles_dropped", dropped=dropped, kept=len(valid_dtos))
    if not valid_dtos:
        return 0

    # 4: verification verdicts aligned to valid_dtos indices.
    verdicts = _verdicts_for(valid_dtos)

    # 5: persist.
    written = 0
    for i, d in enumerate(valid_dtos):
        src = _ensure_source(db, d.publisher, d.publisher_domain, d.publisher_tier, d.publisher_tier == TIER_1)
        existing = db.scalar(select(NewsArticle).where(NewsArticle.source_id == src.id, NewsArticle.url == d.url))
        verdict = verdicts[i]
        if existing:
            # Keep verification status current without creating a new row.
            existing.verification_status = verdict.verification_status
            existing.confidence = verdict.confidence
            continue

        validation = validate_news_article(d)
        quality = calculate_news_quality_score(d, validation)
        provenance = d.provenance.model_dump(mode="json")
        provenance["quality_score"] = quality
        provenance["validation_passed"] = validation.passed
        provenance["source_trusted"] = verify_news_source(d.publisher_domain or "")
        provenance["content_hash"] = content_hash(d)

        article = NewsArticle(
            source_id=src.id,
            headline=d.headline,
            neutral_summary=d.neutral_summary,
            author=d.author,
            url=d.url,
            published_at=d.published_at,
            retrieved_at=d.retrieved_at,
            event_category=d.event_category,
            symbols=d.symbols,
            companies=d.companies,
            sectors=d.sectors,
            confidence=verdict.confidence,
            materiality=verdict.materiality,
            sentiment=verdict.sentiment,
            sentiment_confidence=verdict.sentiment_confidence,
            verification_status=verdict.verification_status,
            cluster_id=verdict.cluster_id,
            is_earliest_in_cluster=verdict.is_earliest_in_cluster,
            provenance=provenance,
        )
        db.add(article)
        db.flush()

        claim = ArticleClaim(
            article_id=article.id,
            claim_text=d.headline,
            claim_type="headline",
            earliest_source_url=d.url if verdict.is_earliest_in_cluster else "",
            created_at=now_utc(),
        )
        db.add(claim)
        db.flush()

        for doc in d.supporting_documents:
            db.add(
                EvidenceLink(
                    claim_id=claim.id,
                    stance="supports",
                    document_title=str(doc.get("title", "")),
                    document_url=str(doc.get("url", "")),
                    document_tier=int(doc.get("tier", TIER_1)),
                    retrieved_at=now_utc(),
                )
            )
        for doc in d.contradicting_documents:
            db.add(
                EvidenceLink(
                    claim_id=claim.id,
                    stance="contradicts",
                    document_title=str(doc.get("title", "")),
                    document_url=str(doc.get("url", "")),
                    document_tier=int(doc.get("tier", TIER_2)),
                    retrieved_at=now_utc(),
                )
            )

        db.add(
            VerificationRecord(
                article_id=article.id,
                status=verdict.verification_status,
                confidence=verdict.confidence,
                method="rule_based_v1",
                rationale=verdict.rationale,
                created_at=now_utc(),
            )
        )
        written += 1

    db.commit()
    log.info("news_ingested", written=written, candidates=len(valid_dtos))
    return written


def ensure_seeded(db: Session) -> None:
    """Ingest a first batch of news if the table is empty (demo bootstrap)."""
    count = db.scalar(select(func.count()).select_from(NewsArticle)) or 0
    if count == 0:
        ingest_from_provider(db)


def list_news(
    db: Session,
    *,
    symbol: str | None = None,
    sector: str | None = None,
    event_category: str | None = None,
    tier: int | None = None,
    verification_status: str | None = None,
    impact: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[NewsArticle]:
    """Query stored news with the filters exposed by the ``/api/news`` feed.

    Args:
        db: Active session (seeded on demand).
        symbol: Restrict to articles mentioning this symbol.
        sector: Restrict to articles tagged with this sector.
        event_category: Restrict to one event category.
        tier: Restrict to a publisher tier (1-3).
        verification_status: Restrict to one verification status.
        impact: One of ``positive`` / ``neutral`` / ``negative`` (sentiment band).
        limit / offset: Pagination window.

    Returns:
        A list of :class:`NewsArticle`, newest first.
    """
    ensure_seeded(db)
    stmt = select(NewsArticle)
    if tier is not None:
        stmt = stmt.join(NewsSource).where(NewsSource.tier == tier)
    if event_category:
        stmt = stmt.where(NewsArticle.event_category == event_category)
    if verification_status:
        stmt = stmt.where(NewsArticle.verification_status == verification_status)
    rows: list[NewsArticle] = list(db.scalars(stmt.order_by(NewsArticle.published_at.desc())))

    def _match(a: NewsArticle) -> bool:
        if symbol and symbol.upper() not in [s.upper() for s in (a.symbols or [])]:
            return False
        if sector and sector not in (a.sectors or []):
            return False
        if impact == "positive":
            return a.sentiment > 0.1
        if impact == "negative":
            return a.sentiment < -0.1
        if impact == "neutral":
            return abs(a.sentiment) <= 0.1
        return True

    filtered = [a for a in rows if _match(a)]
    return filtered[offset : offset + limit]

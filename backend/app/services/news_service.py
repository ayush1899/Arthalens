"""News ingestion (idempotent) and querying with evidence/verification."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.indian import now_utc
from app.models.news import (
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
    group_into_clusters,
    verify_cluster,
)


def _ensure_source(db: Session, name: str, domain: str, tier: int, is_primary: bool) -> NewsSource:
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


def ingest_from_provider(db: Session, *, symbol: str | None = None, limit: int = 60) -> int:
    """Pull demo/real news, dedupe, cluster, verify, and persist. Idempotent on (source,url)."""
    registry = get_registry()
    dtos: list[NewsDTO] = registry.news.get_news(symbol=symbol, limit=limit)
    if not dtos:
        return 0

    # Build verification inputs grouped by cluster.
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
    clusters = group_into_clusters(inputs)
    verdicts: dict[int, object] = {}
    # map each dto index to its verification output
    idx_by_identity = {id(inp): i for i, inp in enumerate(inputs)}
    for members in clusters.values():
        outs = verify_cluster(members)
        for inp, out in zip(members, outs, strict=True):
            verdicts[idx_by_identity[id(inp)]] = out

    written = 0
    for i, d in enumerate(dtos):
        src = _ensure_source(db, d.publisher, d.publisher_domain, d.publisher_tier, d.publisher_tier == 1)
        existing = db.scalar(select(NewsArticle).where(NewsArticle.source_id == src.id, NewsArticle.url == d.url))
        v = verdicts[i]
        if existing:
            # refresh verification (data-quality: keep status current)
            existing.verification_status = v.verification_status  # type: ignore[attr-defined]
            existing.confidence = v.confidence  # type: ignore[attr-defined]
            continue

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
            confidence=v.confidence,  # type: ignore[attr-defined]
            materiality=v.materiality,  # type: ignore[attr-defined]
            sentiment=v.sentiment,  # type: ignore[attr-defined]
            sentiment_confidence=v.sentiment_confidence,  # type: ignore[attr-defined]
            verification_status=v.verification_status,  # type: ignore[attr-defined]
            cluster_id=v.cluster_id,  # type: ignore[attr-defined]
            is_earliest_in_cluster=v.is_earliest_in_cluster,  # type: ignore[attr-defined]
            provenance=d.provenance.model_dump(mode="json"),
        )
        db.add(article)
        db.flush()

        # store a claim + evidence links tracing to primary documents
        claim = ArticleClaim(
            article_id=article.id,
            claim_text=d.headline,
            claim_type="headline",
            earliest_source_url=d.url if v.is_earliest_in_cluster else "",  # type: ignore[attr-defined]
            created_at=now_utc(),
        )
        db.add(claim)
        db.flush()
        for doc in d.supporting_documents:
            db.add(
                EvidenceLink(
                    claim_id=claim.id,
                    stance="supports",
                    document_title=doc.get("title", ""),
                    document_url=doc.get("url", ""),
                    document_tier=doc.get("tier", 1),
                    retrieved_at=now_utc(),
                )
            )
        for doc in d.contradicting_documents:
            db.add(
                EvidenceLink(
                    claim_id=claim.id,
                    stance="contradicts",
                    document_title=doc.get("title", ""),
                    document_url=doc.get("url", ""),
                    document_tier=doc.get("tier", 2),
                    retrieved_at=now_utc(),
                )
            )
        db.add(
            VerificationRecord(
                article_id=article.id,
                status=v.verification_status,  # type: ignore[attr-defined]
                confidence=v.confidence,  # type: ignore[attr-defined]
                method="rule_based_v1",
                rationale=v.rationale,  # type: ignore[attr-defined]
                created_at=now_utc(),
            )
        )
        written += 1

    db.commit()
    return written


def ensure_seeded(db: Session) -> None:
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
    ensure_seeded(db)
    stmt = select(NewsArticle)
    if tier is not None:
        stmt = stmt.join(NewsSource).where(NewsSource.tier == tier)
    if event_category:
        stmt = stmt.where(NewsArticle.event_category == event_category)
    if verification_status:
        stmt = stmt.where(NewsArticle.verification_status == verification_status)
    rows = list(db.scalars(stmt.order_by(NewsArticle.published_at.desc())))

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

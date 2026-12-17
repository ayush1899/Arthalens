"""Verified-news feed with evidence and filters."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.errors import NotFoundError
from app.models.news import ArticleClaim, EvidenceLink, NewsArticle, VerificationRecord
from app.services import news_service

router = APIRouter()


def _article_out(db: Session, a: NewsArticle) -> dict:
    return {
        "id": a.id,
        "headline": a.headline,
        "neutral_summary": a.neutral_summary,
        "publisher": a.source.name if a.source else "",
        "publisher_tier": a.source.tier if a.source else 3,
        "author": a.author,
        "url": a.url,
        "published_at": a.published_at.isoformat(),
        "retrieved_at": a.retrieved_at.isoformat(),
        "event_category": a.event_category,
        "symbols": a.symbols or [],
        "companies": a.companies or [],
        "sectors": a.sectors or [],
        "confidence": a.confidence,
        "materiality": a.materiality,
        "sentiment": a.sentiment,
        "sentiment_confidence": a.sentiment_confidence,
        "verification_status": a.verification_status,
        "cluster_id": a.cluster_id,
        "is_earliest_in_cluster": a.is_earliest_in_cluster,
        "provenance": a.provenance,
    }


@router.get("")
def feed(
    db: Session = Depends(get_db),
    symbol: str | None = None,
    sector: str | None = None,
    event_category: str | None = None,
    tier: int | None = Query(default=None, ge=1, le=3),
    verification_status: str | None = None,
    impact: str | None = Query(default=None, pattern="^(positive|neutral|negative)$"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> dict:
    rows = news_service.list_news(
        db,
        symbol=symbol,
        sector=sector,
        event_category=event_category,
        tier=tier,
        verification_status=verification_status,
        impact=impact,
        limit=limit,
        offset=offset,
    )
    return {
        "count": len(rows),
        "items": [_article_out(db, a) for a in rows],
        "filters": {
            "event_categories": [
                "results",
                "merger",
                "acquisition",
                "management_change",
                "litigation",
                "credit_rating",
                "debt",
                "insider",
                "dividend",
                "corporate_action",
                "regulatory",
                "general",
            ],
            "verification_statuses": [
                "officially_confirmed",
                "corroborated",
                "single_source",
                "unverified",
                "disputed",
                "corrected",
                "retracted",
            ],
            "tiers": [1, 2, 3],
            "impacts": ["positive", "neutral", "negative"],
        },
    }


@router.get("/{article_id}")
def article(article_id: int, db: Session = Depends(get_db)) -> dict:
    a = db.get(NewsArticle, article_id)
    if not a:
        raise NotFoundError("Article not found.")
    claims = list(db.scalars(select(ArticleClaim).where(ArticleClaim.article_id == a.id)))
    evidence = []
    for c in claims:
        for link in db.scalars(select(EvidenceLink).where(EvidenceLink.claim_id == c.id)):
            evidence.append(
                {
                    "claim": c.claim_text,
                    "stance": link.stance,
                    "document_title": link.document_title,
                    "document_url": link.document_url,
                    "document_tier": link.document_tier,
                }
            )
    records = [
        {"status": r.status, "confidence": r.confidence, "method": r.method, "rationale": r.rationale}
        for r in db.scalars(select(VerificationRecord).where(VerificationRecord.article_id == a.id))
    ]
    out = _article_out(db, a)
    out["evidence"] = evidence
    out["verification_records"] = records
    return out

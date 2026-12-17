"""Evidence-oriented news models: sources, articles, claims, evidence links,
verification records. Designed so confidence can be traced to primary documents
and the earliest source, never to sentiment or copy count alone."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UTCDateTime

# source tiers
TIER_1 = 1  # primary authoritative (exchange/SEBI/RBI/gov/company IR/audited)
TIER_2 = 2  # established financial publications / licensed news
TIER_3 = 3  # other identifiable publications with editorial accountability

# verification statuses
VERIFY_OFFICIAL = "officially_confirmed"
VERIFY_CORROBORATED = "corroborated"
VERIFY_SINGLE = "single_source"
VERIFY_UNVERIFIED = "unverified"
VERIFY_DISPUTED = "disputed"
VERIFY_CORRECTED = "corrected"
VERIFY_RETRACTED = "retracted"


class NewsSource(Base, TimestampMixin):
    __tablename__ = "news_sources"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    domain: Mapped[str] = mapped_column(String(160), index=True, default="")
    tier: Mapped[int] = mapped_column(Integer, default=TIER_3, nullable=False)
    editorial_accountability: Mapped[bool] = mapped_column(default=True)
    is_primary: Mapped[bool] = mapped_column(default=False)
    notes: Mapped[str] = mapped_column(Text, default="")


class NewsArticle(Base, TimestampMixin):
    __tablename__ = "news_articles"
    __table_args__ = (
        UniqueConstraint("source_id", "url", name="uq_news_articles_source_id_url"),
        Index("ix_news_articles_published", "published_at"),
        Index("ix_news_articles_cluster", "cluster_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("news_sources.id"), nullable=False)
    headline: Mapped[str] = mapped_column(String(500), nullable=False)
    neutral_summary: Mapped[str] = mapped_column(Text, default="")
    author: Mapped[str | None] = mapped_column(String(200), nullable=True)
    url: Mapped[str] = mapped_column(String(800), nullable=False)
    published_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    retrieved_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)

    event_category: Mapped[str] = mapped_column(String(48), default="general")
    symbols: Mapped[list] = mapped_column(JSON, default=list)  # ["RELIANCE", ...]
    companies: Mapped[list] = mapped_column(JSON, default=list)
    sectors: Mapped[list] = mapped_column(JSON, default=list)

    # scoring (explainable, bounded 0..1)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    materiality: Mapped[float] = mapped_column(Float, default=0.0)
    sentiment: Mapped[float] = mapped_column(Float, default=0.0)  # -1..1
    sentiment_confidence: Mapped[float] = mapped_column(Float, default=0.0)

    verification_status: Mapped[str] = mapped_column(String(32), default=VERIFY_UNVERIFIED)
    cluster_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_earliest_in_cluster: Mapped[bool] = mapped_column(default=False)
    correction_of_id: Mapped[int | None] = mapped_column(ForeignKey("news_articles.id"), nullable=True)

    provenance: Mapped[dict] = mapped_column(JSON, nullable=False)

    source: Mapped[NewsSource] = relationship(lazy="joined")
    claims: Mapped[list[ArticleClaim]] = relationship(back_populates="article", cascade="all, delete-orphan")


class ArticleClaim(Base):
    """A discrete factual claim extracted from an article."""

    __tablename__ = "article_claims"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    article_id: Mapped[int] = mapped_column(ForeignKey("news_articles.id", ondelete="CASCADE"), nullable=False)
    claim_text: Mapped[str] = mapped_column(Text, nullable=False)
    claim_type: Mapped[str] = mapped_column(String(48), default="statement")
    earliest_source_url: Mapped[str] = mapped_column(String(800), default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)

    article: Mapped[NewsArticle] = relationship(back_populates="claims")
    evidence: Mapped[list[EvidenceLink]] = relationship(back_populates="claim", cascade="all, delete-orphan")


class EvidenceLink(Base):
    """Links a claim to a supporting OR contradicting primary document."""

    __tablename__ = "evidence_links"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    claim_id: Mapped[int] = mapped_column(ForeignKey("article_claims.id", ondelete="CASCADE"), nullable=False)
    stance: Mapped[str] = mapped_column(String(16), default="supports")  # supports|contradicts
    document_title: Mapped[str] = mapped_column(String(400), default="")
    document_url: Mapped[str] = mapped_column(String(800), nullable=False)
    document_tier: Mapped[int] = mapped_column(Integer, default=TIER_1)
    retrieved_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)

    claim: Mapped[ArticleClaim] = relationship(back_populates="evidence")


class VerificationRecord(Base):
    """Audit of how an article's verification status/confidence was derived."""

    __tablename__ = "verification_records"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    article_id: Mapped[int] = mapped_column(
        ForeignKey("news_articles.id", ondelete="CASCADE"), index=True, nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    method: Mapped[str] = mapped_column(String(64), default="rule_based_v1")
    rationale: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)

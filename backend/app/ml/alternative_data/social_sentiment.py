"""Alternative data foundation: social-media sentiment aggregation.

Provides the data model and aggregation interface for social signals (Twitter /
X, Reddit, StockTwits, …). Live connectors are intentionally out of scope; this
module defines the contracts, aggregation, time-series construction, engagement
velocity metrics and cross-asset correlation that a future real-time ingester
will populate.

Point-in-time safety
---------------------
Every post carries a ``created_at`` timestamp; aggregation windows and the
time-series builder only ever look backwards, and :meth:`SocialMediaCollector.get_posts`
filters strictly by timestamp so a signal for time *t* never includes a post
created at or after *t*.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum

from app.core.indian import now_utc
from app.core.logging import get_logger
from app.ml.attribution.market_impact import pearson_correlation

log = get_logger("social_sentiment")

SOCIAL_FEATURE_VERSION = "social_features_v1.0"


class SocialPlatform(StrEnum):
    """Supported social data source."""

    TWITTER = "twitter"
    REDDIT = "reddit"
    STOCKTWITS = "stocktwits"
    SEEKING_ALPHA = "seeking_alpha"
    MONEYCONTROL = "moneycontrol"


@dataclass
class SocialPost:
    """A single social-media post about a symbol."""

    post_id: str
    platform: SocialPlatform
    text: str
    author: str
    likes: int = 0
    shares: int = 0
    replies: int = 0
    impressions: int = 0
    sentiment_score: float | None = None
    sentiment_confidence: float | None = None
    created_at: datetime = field(default_factory=now_utc)
    fetched_at: datetime = field(default_factory=now_utc)
    mentioned_symbol: str | None = None

    def engagement_score(self) -> float:
        """Weighted engagement normalised by (thousands of) impressions."""
        raw = self.likes * 1.0 + self.shares * 2.0 + self.replies * 1.5
        denominator = max(1.0, self.impressions / 1000.0)
        return round(raw / denominator, 4)


@dataclass
class SocialSignal:
    """Aggregated social sentiment for one symbol/platform over a window."""

    symbol: str
    platform: SocialPlatform
    start_time: datetime
    end_time: datetime
    post_count: int = 0
    avg_sentiment: float = 0.0
    sentiment_std: float = 0.0
    total_engagement: float = 0.0
    engagement_per_post: float = 0.0
    sentiment_trend: float = 0.0
    post_velocity_per_hour: float = 0.0
    is_anomalous: bool = False
    anomaly_score: float = 0.0


@dataclass(frozen=True)
class SentimentTimeSeriesPoint:
    """One bucket in a social sentiment time series."""

    bucket_start: datetime
    post_count: int
    avg_sentiment: float
    total_engagement: float


class SocialMediaCollector:
    """Collects and queries :class:`SocialPost` objects.

    This is an in-memory reference implementation that a live connector can
    subclass or replace while keeping the same query surface.
    """

    def __init__(self) -> None:
        self.posts: list[SocialPost] = []

    def add_post(self, post: SocialPost) -> None:
        self.posts.append(post)

    def get_posts(
        self,
        *,
        symbol: str | None = None,
        platform: SocialPlatform | None = None,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
    ) -> list[SocialPost]:
        """Return posts matching the filters (``end_time`` is exclusive)."""
        result = self.posts
        if symbol is not None:
            result = [p for p in result if p.mentioned_symbol == symbol]
        if platform is not None:
            result = [p for p in result if p.platform == platform]
        if start_time is not None:
            result = [p for p in result if p.created_at >= start_time]
        if end_time is not None:
            result = [p for p in result if p.created_at < end_time]
        return result


class SocialSentimentAnalyzer:
    """Aggregates posts into :class:`SocialSignal` objects and time series."""

    def __init__(self) -> None:
        self.signals: list[SocialSignal] = []

    def analyze_signal(
        self,
        symbol: str,
        posts: list[SocialPost],
        platform: SocialPlatform,
    ) -> SocialSignal:
        """Aggregate ``posts`` into a single :class:`SocialSignal`."""
        now = now_utc()
        if not posts:
            return SocialSignal(symbol=symbol, platform=platform, start_time=now, end_time=now)

        scored = [p.sentiment_score for p in posts if p.sentiment_score is not None]
        avg_sentiment = statistics.fmean(scored) if scored else 0.0
        sentiment_std = statistics.pstdev(scored) if len(scored) > 1 else 0.0

        total_engagement = sum(p.engagement_score() for p in posts)
        engagement_per_post = total_engagement / len(posts)

        start_time = min(p.created_at for p in posts)
        end_time = max(p.created_at for p in posts)
        span_hours = max((end_time - start_time).total_seconds() / 3600.0, 1e-6)
        post_velocity = len(posts) / span_hours

        signal = SocialSignal(
            symbol=symbol,
            platform=platform,
            start_time=start_time,
            end_time=end_time,
            post_count=len(posts),
            avg_sentiment=round(avg_sentiment, 4),
            sentiment_std=round(sentiment_std, 4),
            total_engagement=round(total_engagement, 4),
            engagement_per_post=round(engagement_per_post, 4),
            sentiment_trend=round(self._trend(posts), 4),
            post_velocity_per_hour=round(post_velocity, 4),
        )
        signal.is_anomalous, signal.anomaly_score = self._detect_anomaly(signal)
        self.signals.append(signal)
        log.info(
            "social_signal",
            symbol=symbol,
            platform=platform.value,
            posts=signal.post_count,
            sentiment=signal.avg_sentiment,
            velocity=signal.post_velocity_per_hour,
        )
        return signal

    def build_time_series(
        self,
        posts: list[SocialPost],
        *,
        bucket: timedelta = timedelta(hours=1),
    ) -> list[SentimentTimeSeriesPoint]:
        """Bucket posts into a backward-looking sentiment time series."""
        if not posts:
            return []
        ordered = sorted(posts, key=lambda p: p.created_at)
        origin = ordered[0].created_at
        bucket_seconds = bucket.total_seconds()
        grouped: dict[int, list[SocialPost]] = {}
        for post in ordered:
            index = int((post.created_at - origin).total_seconds() // bucket_seconds)
            grouped.setdefault(index, []).append(post)

        series: list[SentimentTimeSeriesPoint] = []
        for index in sorted(grouped):
            members = grouped[index]
            scored = [p.sentiment_score for p in members if p.sentiment_score is not None]
            series.append(
                SentimentTimeSeriesPoint(
                    bucket_start=origin + timedelta(seconds=index * bucket_seconds),
                    post_count=len(members),
                    avg_sentiment=round(statistics.fmean(scored), 4) if scored else 0.0,
                    total_engagement=round(sum(p.engagement_score() for p in members), 4),
                )
            )
        return series

    def reddit_discussion_volume(
        self,
        collector: SocialMediaCollector,
        symbol: str,
        *,
        window: timedelta = timedelta(hours=24),
        now: datetime | None = None,
    ) -> int:
        """Count recent Reddit posts mentioning ``symbol`` within ``window``."""
        reference = now or now_utc()
        posts = collector.get_posts(
            symbol=symbol,
            platform=SocialPlatform.REDDIT,
            start_time=reference - window,
            end_time=reference,
        )
        return len(posts)

    @staticmethod
    def _trend(posts: list[SocialPost]) -> float:
        """Second-half minus first-half mean sentiment (chronological)."""
        ordered = sorted(posts, key=lambda p: p.created_at)
        mid = len(ordered) // 2
        if mid == 0:
            return 0.0
        first = [p.sentiment_score for p in ordered[:mid] if p.sentiment_score is not None]
        second = [p.sentiment_score for p in ordered[mid:] if p.sentiment_score is not None]
        if not first or not second:
            return 0.0
        return statistics.fmean(second) - statistics.fmean(first)

    @staticmethod
    def _detect_anomaly(signal: SocialSignal) -> tuple[bool, float]:
        score = 0.0
        if abs(signal.avg_sentiment) > 0.8:
            score += 0.3
        if signal.sentiment_std > 0.7:
            score += 0.2
        if abs(signal.sentiment_trend) > 0.5:
            score += 0.3
        if signal.engagement_per_post > 100.0:
            score += 0.2
        return score > 0.4, round(min(1.0, score), 4)


def cross_asset_social_correlation(
    series_a: list[SentimentTimeSeriesPoint],
    series_b: list[SentimentTimeSeriesPoint],
) -> float:
    """Correlate two symbols' social sentiment over aligned buckets.

    Only buckets present in both series (by ``bucket_start``) are compared, so a
    missing bucket is dropped rather than forward-filled.
    """
    by_time_a = {p.bucket_start: p.avg_sentiment for p in series_a}
    by_time_b = {p.bucket_start: p.avg_sentiment for p in series_b}
    shared = sorted(set(by_time_a) & set(by_time_b))
    if len(shared) < 2:
        return 0.0
    xs = [by_time_a[t] for t in shared]
    ys = [by_time_b[t] for t in shared]
    return round(pearson_correlation(xs, ys), 4)


@dataclass(frozen=True)
class InsiderActivitySummary:
    """Placeholder summary for future insider-filing analysis."""

    symbol: str
    transaction_count: int
    activity_trend: str
    signal_strength: float


class InsiderSignalFramework:
    """Foundation for future insider-filing (Form 4 / SAST) signals."""

    def analyze_insider_activity(
        self,
        symbol: str,
        transactions: list[dict[str, object]],
    ) -> InsiderActivitySummary:
        """Return a neutral placeholder summary (no live data wired yet)."""
        log.info("insider_activity_stub", symbol=symbol, count=len(transactions))
        return InsiderActivitySummary(
            symbol=symbol,
            transaction_count=len(transactions),
            activity_trend="neutral",
            signal_strength=0.0,
        )


@dataclass(frozen=True)
class FundFlowSummary:
    """Placeholder summary for future fund-flow analysis."""

    symbol: str
    flow_count: int
    net_flow: float
    flow_trend: str


class FundFlowFramework:
    """Foundation for future FPI/DII and mutual-fund flow signals."""

    def analyze_fund_flows(
        self,
        symbol: str,
        flows: list[dict[str, object]],
    ) -> FundFlowSummary:
        """Return a neutral placeholder summary (no live data wired yet)."""
        log.info("fund_flow_stub", symbol=symbol, count=len(flows))
        return FundFlowSummary(symbol=symbol, flow_count=len(flows), net_flow=0.0, flow_trend="neutral")

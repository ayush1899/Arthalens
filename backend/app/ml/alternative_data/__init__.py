"""Alternative data module: social sentiment and future signal foundations."""

from app.ml.alternative_data.social_sentiment import (
    SOCIAL_FEATURE_VERSION,
    FundFlowFramework,
    FundFlowSummary,
    InsiderActivitySummary,
    InsiderSignalFramework,
    SentimentTimeSeriesPoint,
    SocialMediaCollector,
    SocialPlatform,
    SocialPost,
    SocialSentimentAnalyzer,
    SocialSignal,
    cross_asset_social_correlation,
)

__all__ = [
    "SOCIAL_FEATURE_VERSION",
    "FundFlowFramework",
    "FundFlowSummary",
    "InsiderActivitySummary",
    "InsiderSignalFramework",
    "SentimentTimeSeriesPoint",
    "SocialMediaCollector",
    "SocialPlatform",
    "SocialPost",
    "SocialSentimentAnalyzer",
    "SocialSignal",
    "cross_asset_social_correlation",
]

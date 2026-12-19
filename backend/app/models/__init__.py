"""Import all models so SQLAlchemy metadata and Alembic see every table."""

from app.models.base import Base
from app.models.company import (
    CompanyFinancial,
    CompanyProfile,
    CorporateAction,
    CorporateFiling,
)
from app.models.fd import FDProduct, FDRateHistory
from app.models.forecast import (
    BacktestRun,
    DailyMarketReportSnapshot,
    Forecast,
    ForecastOutcome,
    ModelDefinition,
    ModelMetric,
    ModelVersion,
)
from app.models.gold import GoldPrice
from app.models.market import (
    Exchange,
    HistoricalBar,
    IndexValue,
    Instrument,
    MarketCalendar,
    MarketQuote,
    SymbolMapping,
)
from app.models.news import (
    ArticleClaim,
    EvidenceLink,
    NewsArticle,
    NewsSource,
    VerificationRecord,
)
from app.models.ops import DataQualityEvent, IngestionRun, ProviderHealth
from app.models.paper import PaperAccount, PaperFill, PaperOrder
from app.models.portfolio import (
    Alert,
    Portfolio,
    PortfolioTransaction,
    Watchlist,
    WatchlistItem,
)
from app.models.user import (
    AuditLog,
    DataCorrection,
    FeatureFlag,
    Role,
    User,
    UserPreference,
    UserSession,
    VerificationToken,
    user_roles,
)

__all__ = [
    "Alert",
    "ArticleClaim",
    "AuditLog",
    "BacktestRun",
    "Base",
    "CompanyFinancial",
    "CompanyProfile",
    "CorporateAction",
    "CorporateFiling",
    "DailyMarketReportSnapshot",
    "DataCorrection",
    "DataQualityEvent",
    "EvidenceLink",
    "Exchange",
    "FDProduct",
    "FDRateHistory",
    "FeatureFlag",
    "Forecast",
    "ForecastOutcome",
    "GoldPrice",
    "HistoricalBar",
    "IndexValue",
    "IngestionRun",
    "Instrument",
    "MarketCalendar",
    "MarketQuote",
    "ModelDefinition",
    "ModelMetric",
    "ModelVersion",
    "NewsArticle",
    "NewsSource",
    "PaperAccount",
    "PaperFill",
    "PaperOrder",
    "Portfolio",
    "PortfolioTransaction",
    "ProviderHealth",
    "Role",
    "SymbolMapping",
    "User",
    "UserPreference",
    "UserSession",
    "VerificationRecord",
    "VerificationToken",
    "Watchlist",
    "WatchlistItem",
    "user_roles",
]

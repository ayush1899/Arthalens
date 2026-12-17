"""Abstract provider interfaces.

Swapping a data vendor means implementing these interfaces and registering the
class; no business logic changes. Every method returns normalized DTOs carrying
provenance. Providers must NEVER silently return synthetic data labelled as live.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date

from app.core.provenance import ProviderMode
from app.providers.dto import (
    BarSeriesDTO,
    BreadthDTO,
    CorporateActionDTO,
    FDProductDTO,
    FilingDTO,
    GoldPriceDTO,
    IndexDTO,
    MacroIndicatorDTO,
    MarketStatusDTO,
    NewsDTO,
    NotificationDTO,
    QuoteDTO,
)


class BaseProvider(ABC):
    name: str = "base"
    mode: ProviderMode = ProviderMode.DEMO

    @abstractmethod
    def health_check(self) -> bool:
        """Return True if the provider is reachable/usable."""


class MarketDataProvider(BaseProvider):
    @abstractmethod
    def get_indices(self, codes: list[str] | None = None) -> list[IndexDTO]: ...

    @abstractmethod
    def get_quote(self, symbol: str, exchange: str = "NSE") -> QuoteDTO | None: ...

    @abstractmethod
    def get_quotes(self, symbols: list[str], exchange: str = "NSE") -> list[QuoteDTO]: ...

    @abstractmethod
    def get_gainers_losers(
        self, universe: str = "NIFTY50", limit: int = 5
    ) -> tuple[list[QuoteDTO], list[QuoteDTO]]: ...

    @abstractmethod
    def get_most_active(self, universe: str = "NIFTY50", limit: int = 5) -> list[QuoteDTO]: ...

    @abstractmethod
    def get_breadth(self, universe: str = "NIFTY50") -> BreadthDTO: ...

    @abstractmethod
    def get_market_status(self, exchange: str = "NSE") -> MarketStatusDTO: ...


class HistoricalDataProvider(BaseProvider):
    @abstractmethod
    def get_bars(
        self,
        symbol: str,
        *,
        exchange: str = "NSE",
        interval: str = "1d",
        start: date | None = None,
        end: date | None = None,
    ) -> BarSeriesDTO | None: ...


class CorporateFilingsProvider(BaseProvider):
    @abstractmethod
    def get_filings(self, symbol: str, exchange: str = "NSE") -> list[FilingDTO]: ...

    @abstractmethod
    def get_corporate_actions(self, symbol: str, exchange: str = "NSE") -> list[CorporateActionDTO]: ...


class NewsProvider(BaseProvider):
    @abstractmethod
    def get_news(self, *, symbol: str | None = None, limit: int = 50) -> list[NewsDTO]: ...


class GoldPriceProvider(BaseProvider):
    @abstractmethod
    def get_prices(self) -> list[GoldPriceDTO]: ...


class FixedDepositProvider(BaseProvider):
    @abstractmethod
    def get_products(self) -> list[FDProductDTO]: ...


class MacroEconomicDataProvider(BaseProvider):
    @abstractmethod
    def get_indicators(self) -> list[MacroIndicatorDTO]: ...


class BrokerProvider(BaseProvider):
    """Execution interface. Real-money execution is disabled by default and must
    not be enabled without the controls documented in docs/COMPLIANCE_CHECKLIST.md."""

    supports_real_execution: bool = False

    @abstractmethod
    def is_execution_enabled(self) -> bool: ...


class NotificationProvider(BaseProvider):
    @abstractmethod
    def send(self, notification: NotificationDTO) -> bool: ...

"""Select providers without falling back to synthetic observations."""

from __future__ import annotations

from functools import lru_cache

from app.core.config import DataMode, settings
from app.core.errors import AppError
from app.core.provenance import ProviderMode
from app.core.logging import get_logger
from app.providers.base import (
    BrokerProvider,
    CorporateFilingsProvider,
    FixedDepositProvider,
    GoldPriceProvider,
    HistoricalDataProvider,
    MacroEconomicDataProvider,
    MarketDataProvider,
    NewsProvider,
    NotificationProvider,
)
from app.providers.fixtures.providers import (
    DisabledBrokerProvider,
    FixtureCorporateFilingsProvider,
    FixtureFixedDepositProvider,
    FixtureGoldPriceProvider,
    FixtureHistoricalDataProvider,
    FixtureMacroEconomicDataProvider,
    FixtureMarketDataProvider,
    FixtureNewsProvider,
    InAppNotificationProvider,
)
from app.providers.open_sources import (
    BrokerMarketDataProvider,
    OpenHistoricalDataProvider,
    OpenMarketDataProvider,
    OpenNewsProvider,
)

log = get_logger("providers")


class ProviderUnavailable(AppError):
    status_code = 503
    code = "provider_unavailable"


class DisconnectedProvider(
    MarketDataProvider,
    HistoricalDataProvider,
    CorporateFilingsProvider,
    GoldPriceProvider,
    FixedDepositProvider,
    MacroEconomicDataProvider,
):
    name = "unconfigured"

    def __init__(self, mode: DataMode):
        self.mode = ProviderMode(mode.value.upper())

    def health_check(self):
        return False

    def _unavailable(self, *args, **kwargs):
        raise ProviderUnavailable("No connected provider for this data source.")

    get_indices = get_quotes = get_filings = get_corporate_actions = _unavailable
    get_prices = get_products = get_indicators = get_most_active = _unavailable
    get_gainers_losers = get_breadth = get_market_status = _unavailable

    def get_quote(self, symbol, exchange="NSE"):
        return None

    def get_bars(self, symbol, **kwargs):
        return None


class ProviderRegistry:
    """Holds the active provider instances for the process."""

    def __init__(self) -> None:
        self._market: MarketDataProvider | None = None
        self._historical: HistoricalDataProvider | None = None
        self._filings: CorporateFilingsProvider | None = None
        self._news: NewsProvider | None = None
        self._gold: GoldPriceProvider | None = None
        self._fd: FixedDepositProvider | None = None
        self._macro: MacroEconomicDataProvider | None = None
        self._broker: BrokerProvider | None = None
        self._notifier: NotificationProvider | None = None
        self._configure()

    def _configure(self) -> None:
        if settings.data_mode == DataMode.DEMO:
            self._market = FixtureMarketDataProvider()
            self._historical = FixtureHistoricalDataProvider()
            self._filings = FixtureCorporateFilingsProvider()
            self._news = FixtureNewsProvider()
            self._gold = FixtureGoldPriceProvider()
            self._fd = FixtureFixedDepositProvider()
            self._macro = FixtureMacroEconomicDataProvider()
        else:
            unavailable = DisconnectedProvider(settings.data_mode)
            self._market = unavailable
            self._historical = unavailable
            from app.providers.upstox_auth import credential

            if settings.broker_name.lower() == "upstox" and credential()[0]:
                broker = BrokerMarketDataProvider()
                self._market = broker
                self._historical = broker
            elif settings.data_mode == DataMode.DELAYED and settings.open_market_enabled:
                self._market = OpenMarketDataProvider()
                self._historical = OpenHistoricalDataProvider()
            from app.providers.ledger import LedgerFilings, LedgerMacro

            self._filings = LedgerFilings()
            self._news = OpenNewsProvider()
            self._gold = unavailable
            self._fd = unavailable
            self._macro = LedgerMacro()
        self._broker = DisabledBrokerProvider()
        self._notifier = InAppNotificationProvider()

    @property
    def market(self) -> MarketDataProvider:
        assert self._market is not None
        return self._market

    @property
    def historical(self) -> HistoricalDataProvider:
        assert self._historical is not None
        return self._historical

    @property
    def filings(self) -> CorporateFilingsProvider:
        assert self._filings is not None
        return self._filings

    @property
    def news(self) -> NewsProvider:
        assert self._news is not None
        return self._news

    @property
    def gold(self) -> GoldPriceProvider:
        assert self._gold is not None
        return self._gold

    @property
    def fd(self) -> FixedDepositProvider:
        assert self._fd is not None
        return self._fd

    @property
    def macro(self) -> MacroEconomicDataProvider:
        assert self._macro is not None
        return self._macro

    @property
    def broker(self) -> BrokerProvider:
        assert self._broker is not None
        return self._broker

    @property
    def notifier(self) -> NotificationProvider:
        assert self._notifier is not None
        return self._notifier

    def all_health(self) -> dict[str, dict]:
        providers = {
            "market": self.market,
            "historical": self.historical,
            "filings": self.filings,
            "news": self.news,
            "gold": self.gold,
            "fd": self.fd,
            "macro": self.macro,
            "broker": self.broker,
            "notifier": self.notifier,
        }
        out: dict[str, dict] = {}
        for kind, prov in providers.items():
            try:
                ok = prov.health_check()
            except Exception as exc:
                ok = False
                log.error("provider_health_error", kind=kind, error=str(exc))
            out[kind] = {"provider": prov.name, "mode": prov.mode.value, "healthy": ok}
        return out


@lru_cache
def get_registry() -> ProviderRegistry:
    return ProviderRegistry()

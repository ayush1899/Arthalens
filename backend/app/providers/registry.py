"""Provider registry.

Chooses concrete providers from configuration. In DEMO mode (default, and
whenever LIVE/DELAYED credentials are absent) it returns the fixture providers
and records that choice, so the app runs fully without ever mislabeling data.

Registering a licensed vendor is a two-line change here once its adapter exists.
"""

from __future__ import annotations

from functools import lru_cache

from app.core.config import DataMode, settings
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
from app.providers.open_sources import OpenHistoricalDataProvider, OpenMarketDataProvider, OpenNewsProvider

log = get_logger("providers")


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
        # LIVE market data requires a configured + credentialed adapter. None ship
        # with the repo (that needs a licence), so we fall back to fixtures and say so.
        if settings.data_mode == DataMode.LIVE and not settings.live_market_configured:
            log.warning(
                "data_mode_live_without_credentials",
                message="LIVE requested but no licensed adapter/credentials; using DEMO fixtures.",
            )
        use_open = settings.data_mode in {DataMode.DELAYED, DataMode.LIVE}
        self._market = (
            OpenMarketDataProvider()
            if use_open and settings.open_market_enabled
            else FixtureMarketDataProvider()
        )
        self._historical = (
            OpenHistoricalDataProvider()
            if use_open and settings.open_market_enabled
            else FixtureHistoricalDataProvider()
        )
        self._filings = FixtureCorporateFilingsProvider()
        self._news = OpenNewsProvider() if use_open else FixtureNewsProvider()
        self._gold = FixtureGoldPriceProvider()
        self._fd = FixtureFixedDepositProvider()
        self._macro = FixtureMacroEconomicDataProvider()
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

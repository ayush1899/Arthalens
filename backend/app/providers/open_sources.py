"""Public/delayed market and attributed publisher-news providers."""

from __future__ import annotations

import email.utils
import time
import xml.etree.ElementTree as ET
from datetime import UTC, date, datetime, timedelta
from datetime import time as clock_time
from html import unescape

import httpx

from app.core.indian import IST, now_utc
from app.core.provenance import (
    DataClass,
    DataQuality,
    LicenceClass,
    Provenance,
    ProviderMode,
    ValidationResult,
)
from app.providers.base import HistoricalDataProvider, MarketDataProvider, NewsProvider
from app.providers.dto import (
    BarDTO,
    BarSeriesDTO,
    BreadthDTO,
    IndexDTO,
    MarketStatusDTO,
    NewsDTO,
    QuoteDTO,
)
from app.providers.fixtures.data import EQUITIES, INDICES
from app.providers.fixtures.providers import (
    FixtureHistoricalDataProvider,
    FixtureMarketDataProvider,
    FixtureNewsProvider,
)

YAHOO_CHART = "https://query1.finance.yahoo.com/v8/finance/chart"


def _delayed_provenance(provider: str, source_url: str, market_ts: datetime, raw_id: str) -> Provenance:
    stale = (now_utc() - market_ts).total_seconds() > timedelta(days=5).total_seconds()
    return Provenance(
        provider_name=provider,
        mode=ProviderMode.DELAYED,
        source_url=source_url,
        exchange_or_institution="Yahoo Finance; underlying exchange feed unverified",
        retrieved_at=now_utc(),
        market_timestamp=market_ts,
        data_class=DataClass.DELAYED,
        delay_seconds=0,
        licence=LicenceClass.UNKNOWN,
        quality=DataQuality.OK,
        validation=ValidationResult.PASSED,
        last_successful_update=now_utc(),
        is_stale=stale,
        staleness_reason="Market timestamp is more than five days old." if stale else None,
        raw_record_id=raw_id,
    )


class OpenMarketDataProvider(MarketDataProvider):
    name = "open-market-yahoo"
    mode = ProviderMode.DELAYED

    def __init__(self) -> None:
        self._fixture = FixtureMarketDataProvider()
        self._cache: dict[str, tuple[float, dict]] = {}

    def _chart(self, yahoo_symbol: str, range_: str = "5d") -> dict | None:
        key = f"{yahoo_symbol}:{range_}"
        cached = self._cache.get(key)
        if cached and cached[0] > time.monotonic():
            return cached[1]
        try:
            with httpx.Client(timeout=12, follow_redirects=True) as client:
                response = client.get(
                    f"{YAHOO_CHART}/{yahoo_symbol}",
                    params={"range": range_, "interval": "1d"},
                    headers={"User-Agent": "ArthaLens/1.0"},
                )
                response.raise_for_status()
                result = response.json().get("chart", {}).get("result")
            if not result:
                return None
            chart = result[0]
            self._cache[key] = (time.monotonic() + 300, chart)
            return chart
        except Exception:
            return None

    def _symbol(self, symbol: str, exchange: str = "NSE") -> str:
        symbol = symbol.upper()
        indices = {
            "NIFTY50": "^NSEI",
            "SENSEX": "^BSESN",
            "BANKNIFTY": "^NSEBANK",
            "NIFTYIT": "^CNXIT",
            "NIFTYMIDCAP": "^CNXMID",
            "GOLD": "GC=F",
            "SILVER": "SI=F",
        }
        if symbol in indices:
            return indices[symbol]
        suffix = "BO" if exchange.upper() == "BSE" else "NS"
        return f"{symbol}.{suffix}"

    def health_check(self) -> bool:
        return self._chart("RELIANCE.NS") is not None

    def get_indices(self, codes: list[str] | None = None) -> list[IndexDTO]:
        output: list[IndexDTO] = []
        for index in INDICES:
            if codes and index["code"] not in codes:
                continue
            chart = self._chart(self._symbol(index["code"]))
            if not chart:
                output.extend(q for q in self._fixture.get_indices(codes) if q.code == index["code"])
                continue
            meta = chart["meta"]
            ts = datetime.fromtimestamp(meta.get("regularMarketTime") or now_utc().timestamp(), tz=UTC)
            price = float(meta.get("regularMarketPrice") or 0)
            previous = float(meta.get("chartPreviousClose") or price)
            source_url = f"{YAHOO_CHART}/{self._symbol(index['code'])}"
            output.append(
                IndexDTO(
                    code=index["code"],
                    name=index["name"],
                    value=price,
                    change=price - previous,
                    change_pct=((price - previous) / previous * 100) if previous else 0,
                    high=meta.get("regularMarketDayHigh"),
                    low=meta.get("regularMarketDayLow"),
                    prev_close=previous,
                    market_ts=ts,
                    provenance=_delayed_provenance(
                        self.name,
                        source_url,
                        ts,
                        f"chart:{index['code']}:{int(ts.timestamp())}",
                    ),
                )
            )
        return output

    def get_quote(self, symbol: str, exchange: str = "NSE") -> QuoteDTO | None:
        asset_exchange = "COMEX" if symbol.upper() in {"GOLD", "SILVER"} else exchange.upper()
        chart_symbol = self._symbol(symbol, asset_exchange)
        chart = self._chart(chart_symbol)
        if not chart:
            return self._fixture.get_quote(symbol, asset_exchange)
        meta = chart["meta"]
        ts = datetime.fromtimestamp(meta.get("regularMarketTime") or now_utc().timestamp(), tz=UTC)
        price = float(meta.get("regularMarketPrice") or 0)
        previous = float(meta.get("chartPreviousClose") or price)
        return QuoteDTO(
            symbol=symbol.upper(),
            exchange=asset_exchange,
            name=meta.get("longName") or meta.get("shortName") or symbol.upper(),
            last_price=price,
            change=price - previous,
            change_pct=((price - previous) / previous * 100) if previous else 0,
            open=meta.get("regularMarketOpen"),
            high=meta.get("regularMarketDayHigh"),
            low=meta.get("regularMarketDayLow"),
            prev_close=previous,
            volume=meta.get("regularMarketVolume"),
            week52_high=meta.get("fiftyTwoWeekHigh"),
            week52_low=meta.get("fiftyTwoWeekLow"),
            market_ts=ts,
            provenance=_delayed_provenance(
                self.name,
                f"{YAHOO_CHART}/{chart_symbol}",
                ts,
                f"chart:{chart_symbol}:{int(ts.timestamp())}",
            ),
        )

    def get_quotes(self, symbols: list[str], exchange: str = "NSE") -> list[QuoteDTO]:
        result = []
        for symbol in symbols:
            quote = self.get_quote(symbol, exchange)
            if quote:
                result.append(quote)
        return result

    def get_gainers_losers(self, universe: str = "NIFTY50", limit: int = 5):
        quotes = self.get_quotes([item["symbol"] for item in EQUITIES])
        gainers = sorted((q for q in quotes if q.change_pct > 0), key=lambda q: q.change_pct, reverse=True)[:limit]
        losers = sorted((q for q in quotes if q.change_pct < 0), key=lambda q: q.change_pct)[:limit]
        return (gainers, losers) if gainers or losers else self._fixture.get_gainers_losers(universe, limit)

    def get_most_active(self, universe: str = "NIFTY50", limit: int = 5) -> list[QuoteDTO]:
        quotes = self.get_quotes([item["symbol"] for item in EQUITIES])
        return sorted(quotes, key=lambda q: q.volume or 0, reverse=True)[:limit]

    def get_breadth(self, universe: str = "NIFTY50") -> BreadthDTO:
        quotes = self.get_quotes([item["symbol"] for item in EQUITIES])
        if not quotes:
            return self._fixture.get_breadth(universe)
        advances = sum(q.change_pct > 0 for q in quotes)
        declines = sum(q.change_pct < 0 for q in quotes)
        ts = max((q.market_ts for q in quotes), default=now_utc())
        return BreadthDTO(
            advances=advances,
            declines=declines,
            unchanged=len(quotes) - advances - declines,
            advance_decline_ratio=round(advances / declines, 2) if declines else float(advances),
            provenance=_delayed_provenance(self.name, YAHOO_CHART, ts, f"breadth:{universe}:{int(ts.timestamp())}"),
        )

    def get_market_status(self, exchange: str = "NSE") -> MarketStatusDTO:
        now = datetime.now(IST)
        state = "closed"
        if now.weekday() < 5:
            if clock_time(9, 0) <= now.time() < clock_time(9, 15):
                state = "pre_open"
            elif clock_time(9, 15) <= now.time() <= clock_time(15, 30):
                state = "open"
        return MarketStatusDTO(
            exchange=exchange,
            state=state,
            session_label={"open": "Normal session", "pre_open": "Pre-open", "closed": "Closed"}[state],
            next_session_at=None,
            as_of=now.astimezone(UTC),
            provenance=_delayed_provenance(self.name, YAHOO_CHART, now.astimezone(UTC), f"status:{exchange}"),
        )


class OpenHistoricalDataProvider(HistoricalDataProvider):
    name = "open-historical-yahoo"
    mode = ProviderMode.DELAYED

    def __init__(self) -> None:
        self._market = OpenMarketDataProvider()
        self._fixture = FixtureHistoricalDataProvider()

    def health_check(self) -> bool:
        return self._market.health_check()

    def get_bars(
        self,
        symbol: str,
        *,
        exchange: str = "NSE",
        interval: str = "1d",
        start: date | None = None,
        end: date | None = None,
    ) -> BarSeriesDTO | None:
        asset_exchange = "COMEX" if symbol.upper() in {"GOLD", "SILVER"} else exchange
        chart_symbol = self._market._symbol(symbol, asset_exchange)
        chart = self._market._chart(chart_symbol, "10y")
        if not chart:
            return self._fixture.get_bars(symbol, exchange=asset_exchange, interval=interval, start=start, end=end)
        timestamps = chart.get("timestamp") or []
        quote = chart.get("indicators", {}).get("quote", [{}])[0]
        adj = chart.get("indicators", {}).get("adjclose", [{}])[0].get("adjclose")
        bars = []
        for i, timestamp in enumerate(timestamps):
            bar_date = datetime.fromtimestamp(timestamp, tz=UTC).date()
            if start and bar_date < start:
                continue
            if end and bar_date > end:
                continue
            try:
                values = [quote.get(key, [None])[i] for key in ("open", "high", "low", "close")]
                if any(value is None for value in values):
                    continue
                close = float(values[3])
                adj_close = float(adj[i]) if adj and i < len(adj) and adj[i] is not None else close
                bars.append(
                    BarDTO(
                        bar_date=bar_date,
                        open=float(values[0]),
                        high=float(values[1]),
                        low=float(values[2]),
                        close=close,
                        adj_close=adj_close,
                        volume=int(quote.get("volume", [0])[i] or 0),
                    )
                )
            except (IndexError, TypeError, ValueError):
                continue
        if not bars:
            return self._fixture.get_bars(symbol, exchange=asset_exchange, interval=interval, start=start, end=end)
        market_ts = datetime.combine(bars[-1].bar_date, clock_time(15, 30), tzinfo=IST)
        return BarSeriesDTO(
            symbol=symbol.upper(),
            exchange=asset_exchange,
            interval=interval,
            bars=bars,
            provenance=_delayed_provenance(
                self.name,
                f"{YAHOO_CHART}/{chart_symbol}",
                market_ts,
                f"bars:{chart_symbol}:{len(bars)}",
            ),
        )


RSS_FEEDS = [
    ("NDTV Profit", "ndtvprofit.com", 2, "https://feeds.feedburner.com/NDTVProfit-Latest"),
    ("The Hindu Business", "thehindu.com", 2, "https://www.thehindu.com/business/markets/feeder/default.rss"),
    ("Moneycontrol", "moneycontrol.com", 2, "https://www.moneycontrol.com/rss/latestnews.xml"),
]


class OpenNewsProvider(NewsProvider):
    name = "open-news-rss"
    mode = ProviderMode.DELAYED

    def __init__(self) -> None:
        self._fixture = FixtureNewsProvider()

    def health_check(self) -> bool:
        return bool(self.get_news(limit=1))

    def get_news(self, *, symbol: str | None = None, limit: int = 50) -> list[NewsDTO]:
        items: list[NewsDTO] = []
        for publisher, domain, tier, url in RSS_FEEDS:
            try:
                with httpx.Client(timeout=10, follow_redirects=True) as client:
                    response = client.get(url, headers={"User-Agent": "ArthaLens/1.0"})
                    response.raise_for_status()
                root = ET.fromstring(response.text)
                for item in root.findall(".//item")[:limit]:
                    title = unescape((item.findtext("title") or "").strip())
                    link = (item.findtext("link") or "").strip()
                    if not title or not link:
                        continue
                    raw_date = (item.findtext("pubDate") or "").strip()
                    try:
                        published = email.utils.parsedate_to_datetime(raw_date) if raw_date else now_utc()
                        if published.tzinfo is None:
                            published = published.replace(tzinfo=UTC)
                    except Exception:
                        published = now_utc()
                    if symbol and symbol.upper() not in title.upper():
                        continue
                    retrieved = now_utc()
                    items.append(
                        NewsDTO(
                            headline=title,
                            neutral_summary=(item.findtext("description") or "")[:500],
                            publisher=publisher,
                            publisher_domain=domain,
                            publisher_tier=tier,
                            url=link,
                            published_at=published,
                            retrieved_at=retrieved,
                            event_category="general",
                            symbols=[symbol.upper()] if symbol else [],
                            provenance=Provenance(
                                provider_name=self.name,
                                mode=ProviderMode.DELAYED,
                                source_url=url,
                                exchange_or_institution="publisher RSS",
                                retrieved_at=retrieved,
                                market_timestamp=published,
                                data_class=DataClass.DELAYED,
                                delay_seconds=900,
                                licence=LicenceClass.UNKNOWN,
                                quality=DataQuality.OK,
                                validation=ValidationResult.PASSED,
                                last_successful_update=retrieved,
                                raw_record_id=f"rss:{domain}:{link}",
                            ),
                        )
                    )
                    if len(items) >= limit:
                        break
            except Exception:
                continue
            if len(items) >= limit:
                break
        return items[:limit] if items else self._fixture.get_news(symbol=symbol, limit=limit)

"""Public/delayed market and attributed publisher-news providers."""

from __future__ import annotations

import math
from urllib.parse import quote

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

YAHOO_CHART = "https://query1.finance.yahoo.com/v8/finance/chart"


def _delayed_provenance(provider: str, source_url: str, market_ts: datetime, raw_id: str) -> Provenance:
    stale = (now_utc() - market_ts).total_seconds() > timedelta(days=5).total_seconds()
    return Provenance(
        provider_name=provider,
        mode=ProviderMode.DELAYED,
        source_url=source_url,
        exchange_or_institution=(
            "Upstox" if provider == "upstox-market-data" else "Yahoo Finance; underlying exchange feed unverified"
        ),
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
        self._cache: dict[str, tuple[float, dict | None]] = {}

    def _chart(self, yahoo_symbol: str, range_: str = "5d") -> dict | None:
        key = f"{yahoo_symbol}:{range_}"
        cached = self._cache.get(key)
        if cached and cached[0] > time.monotonic():
            return cached[1]
        try:
            with httpx.Client(timeout=12, follow_redirects=True) as client:
                response = client.get(
                    f"{YAHOO_CHART}/{yahoo_symbol}",
                    params={"range": range_, "period1": "2000-01-01", "interval": "1d"},
                    headers={"User-Agent": "ArthaLens/1.0"},
                )
                response.raise_for_status()
                result = response.json().get("chart", {}).get("result")
            if not result:
                self._cache[key] = (time.monotonic() + 60, None)
                return None
            chart = result[0]
            self._cache[key] = (time.monotonic() + 300, chart)
            return chart
        except Exception:
            self._cache[key] = (time.monotonic() + 60, None)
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
            return None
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
        return gainers, losers

    def get_most_active(self, universe: str = "NIFTY50", limit: int = 5) -> list[QuoteDTO]:
        quotes = self.get_quotes([item["symbol"] for item in EQUITIES])
        return sorted(quotes, key=lambda q: q.volume or 0, reverse=True)[:limit]

    def get_breadth(self, universe: str = "NIFTY50") -> BreadthDTO:
        quotes = self.get_quotes([item["symbol"] for item in EQUITIES])
        if not quotes:
            return BreadthDTO(
                advances=0,
                declines=0,
                unchanged=0,
                advance_decline_ratio=0,
                provenance=Provenance(
                    provider_name=self.name,
                    mode=self.mode,
                    source_url=YAHOO_CHART,
                    data_class=DataClass.DELAYED,
                    licence=LicenceClass.UNKNOWN,
                    quality=DataQuality.MISSING,
                    validation=ValidationResult.FAILED,
                    is_stale=True,
                    staleness_reason="No current quotes available",
                ),
            )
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
        chart = self._market._chart(chart_symbol, "max")
        if not chart:
            return None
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
            return None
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


class BrokerMarketDataProvider(OpenMarketDataProvider, HistoricalDataProvider):
    """Upstox market-data adapter. Uses user-held API credentials only."""

    name = "upstox-market-data"
    mode = ProviderMode.DELAYED
    supports_historical = True

    def __init__(self) -> None:
        super().__init__()
        from app.core.config import settings

        from app.providers.upstox_auth import credential

        self.access_token, self.token_expiry = credential()
        self.api_key = settings.broker_api_key
        self.base_url = "https://api.upstox.com/v3"
        self.ws_url = settings.broker_ws_url
        self.instrument_keys = self._load_instruments()
        self._stream_thread = None
        self._stream_stop = None
        self._stream_quotes: dict[str, QuoteDTO] = {}

    @staticmethod
    def _load_instruments() -> dict[str, str]:
        from app.core.config import settings

        from app.providers.upstox_auth import DEFAULT_MASTER

        path = settings.broker_instrument_key or DEFAULT_MASTER
        try:
            import json
            from pathlib import Path

            payload = json.loads(Path(path).read_text(encoding="utf-8"))
            return {str(key).upper(): str(value) for key, value in payload.items()}
        except (OSError, ValueError, TypeError):
            return {}

    def _headers(self) -> dict[str, str]:
        if self.token_expiry and now_utc() >= self.token_expiry:
            self.access_token = ""
            raise httpx.HTTPError("Upstox session expired. Sign in again.")
        return {"Authorization": f"Bearer {self.access_token}", "Accept": "application/json", "Api-Version": "2.0"}

    def start_stream(self, symbols: list[str] | None = None) -> bool:
        """Start an optional local Upstox WebSocket cache. Call from a supervisor."""
        import threading

        selected = symbols or list(self.instrument_keys)
        keys = [self.instrument_keys[symbol.upper()] for symbol in selected if symbol.upper() in self.instrument_keys]
        if len(keys) > 5000:
            return False
        if not keys or self._stream_thread and self._stream_thread.is_alive():
            return bool(keys)
        self._stream_stop = threading.Event()
        self._stream_thread = threading.Thread(
            target=self._stream_loop, args=(keys, self._stream_stop), daemon=True, name="arthalens-upstox-feed"
        )
        self._stream_thread.start()
        return True

    def update_stream(self, symbols: list[str]) -> bool:
        if self._stream_stop:
            self._stream_stop.set()
        self._stream_thread = None
        return self.start_stream(symbols)

    def _stream_loop(self, keys: list[str], stop) -> None:
        import asyncio
        import random
        from app.providers.upstox_feed import subscription, decode

        lookup = {key: symbol for symbol, key in self.instrument_keys.items()}

        async def consume() -> None:
            import websockets

            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(
                    "https://api.upstox.com/v3/feed/market-data-feed/authorize", headers=self._headers()
                )
                response.raise_for_status()
                uri = response.json()["data"]["authorized_redirect_uri"]
            if not uri.startswith("wss://"):
                raise ValueError("Invalid authorised socket")
            async with websockets.connect(uri, ping_interval=20) as socket:
                await socket.send(subscription(keys))
                while not stop.is_set():
                    message = await asyncio.wait_for(socket.recv(), timeout=45)
                    if stop.is_set():
                        break
                    for instrument_key, price, previous, ts in decode(message):
                        symbol = lookup.get(instrument_key)
                        if not symbol:
                            continue
                        self._stream_quotes[symbol] = QuoteDTO(
                            symbol=symbol,
                            last_price=float(price),
                            change=float(price) - previous,
                            change_pct=(float(price) / previous - 1) * 100 if previous else 0,
                            prev_close=previous,
                            market_ts=ts,
                            provenance=Provenance(
                                provider_name=self.name,
                                mode=ProviderMode.LIVE,
                                source_url="https://api.upstox.com/v3/feed/market-data-feed",
                                exchange_or_institution="Upstox WebSocket",
                                retrieved_at=now_utc(),
                                market_timestamp=ts,
                                data_class=DataClass.REAL_TIME,
                                licence=LicenceClass.UNKNOWN,
                                quality=DataQuality.OK,
                                validation=ValidationResult.PASSED,
                                raw_record_id=f"ws:{instrument_key}:{int(ts.timestamp())}",
                            ),
                        )

        delay = 1
        while not stop.is_set() and self.access_token:
            try:
                asyncio.run(consume())
            except ImportError:
                return
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code in (401, 403):
                    return
            except Exception:
                pass
            stop.wait(delay + random.random())
            delay = min(delay * 2, 60)

    def stop_stream(self) -> None:
        if self._stream_stop:
            self._stream_stop.set()

    def health_check(self) -> bool:
        if not self.access_token:
            return False
        try:
            with httpx.Client(timeout=8) as client:
                response = client.get("https://api.upstox.com/v2/user/profile", headers=self._headers())
                if response.status_code == 200 and self.instrument_keys:
                    self.start_stream(list(self.instrument_keys)[:100])
                    return True
                return False
        except httpx.HTTPError:
            return False

    def get_indices(self, codes: list[str] | None = None) -> list[IndexDTO]:
        return super().get_indices(codes)

    def get_quote(self, symbol: str, exchange: str = "NSE") -> QuoteDTO | None:
        streamed = self._stream_quotes.get(symbol.upper())
        if streamed and 0 <= (now_utc() - streamed.market_ts).total_seconds() < 60:
            return streamed
        key = self.instrument_keys.get(symbol.upper())
        if not key:
            return None
        try:
            with httpx.Client(timeout=10) as client:
                response = client.get(
                    "https://api.upstox.com/v2/market-quote/quotes",
                    params={"instrument_key": key},
                    headers=self._headers(),
                )
                response.raise_for_status()
            values = response.json().get("data", {})
            item = next(iter(values.values()), {})
            if item.get("instrument_token") != key:
                return None
            price = float(item["last_price"])
            previous = float(item["ohlc"]["close"])
            if not all(math.isfinite(v) and v > 0 for v in (price, previous)):
                return None
            timestamp = str(item["timestamp"])
            ts = (
                datetime.fromtimestamp(int(timestamp) / 1000, tz=UTC)
                if timestamp.isdigit()
                else datetime.fromisoformat(timestamp)
            )
            if ts.tzinfo is None or ts > now_utc() + timedelta(minutes=1):
                return None
            return QuoteDTO(
                symbol=symbol.upper(),
                exchange=exchange,
                name=item.get("name", symbol),
                last_price=price,
                change=price - previous,
                change_pct=(price / previous - 1) * 100 if previous else 0,
                open=item.get("ohlc", {}).get("open"),
                high=item.get("ohlc", {}).get("high"),
                low=item.get("ohlc", {}).get("low"),
                prev_close=previous,
                volume=item.get("volume"),
                market_ts=ts,
                provenance=Provenance(
                    provider_name=self.name,
                    mode=ProviderMode.DELAYED,
                    source_url="https://api.upstox.com/v2/market-quote/quotes",
                    exchange_or_institution="Upstox",
                    retrieved_at=now_utc(),
                    market_timestamp=ts,
                    data_class=DataClass.DELAYED,
                    licence=LicenceClass.UNKNOWN,
                    quality=DataQuality.OK,
                    validation=ValidationResult.PASSED,
                    is_stale=now_utc() - ts > timedelta(minutes=15),
                    raw_record_id=f"upstox:{key}:{int(ts.timestamp())}",
                ),
            )
        except (httpx.HTTPError, ValueError, TypeError, KeyError):
            return None

    def candle_windows(self, symbol: str, start: date, end: date, interval: str):
        """Yield bounded, non-overlapping windows of raw broker candles."""
        import random
        import time

        units = {"1d": "days/1", "1h": "hours/1", **{f"{n}m": f"minutes/{n}" for n in (1, 3, 5, 15, 30)}}
        key = self.instrument_keys.get(symbol.upper())
        if not key or interval not in units or start > end:
            raise ValueError("Unknown symbol, invalid range or unsupported interval")
        limit = 3650 if interval == "1d" else 28
        with httpx.Client(timeout=30) as client:
            while start <= end:
                stop = min(start + timedelta(days=limit - 1), end)
                url = f"{self.base_url}/historical-candle/{quote(key, safe='')}/{units[interval]}/{stop}/{start}"
                for attempt in range(4):
                    try:
                        response = client.get(url, headers=self._headers())
                        if response.status_code not in (429, 500, 502, 503, 504) or attempt == 3:
                            response.raise_for_status()
                            break
                    except httpx.TransportError:
                        if attempt == 3:
                            raise
                    time.sleep(2**attempt + random.random())
                candles = response.json()["data"]["candles"]
                if not isinstance(candles, list):
                    raise ValueError("Invalid candle response")
                yield start, stop, candles
                start = stop + timedelta(days=1)

    def get_bars(
        self,
        symbol: str,
        *,
        exchange: str = "NSE",
        interval: str = "1d",
        start: date | None = None,
        end: date | None = None,
    ) -> BarSeriesDTO | None:
        key = self.instrument_keys.get(symbol.upper())
        if not key or interval != "1d":
            return None
        end_date = end or date.today()
        from app.core.config import settings

        start_date = start or end_date - timedelta(days=365 * settings.historical_years)
        try:
            rows = [
                row for _, _, candles in self.candle_windows(symbol, start_date, end_date, interval) for row in candles
            ]
            bars = [
                BarDTO(
                    bar_date=date.fromisoformat(row[0][:10]),
                    open=float(row[1]),
                    high=float(row[2]),
                    low=float(row[3]),
                    close=float(row[4]),
                    volume=int(row[5]),
                    adj_close=float(row[4]),
                )
                for row in rows
            ]
            bars.sort(key=lambda bar: bar.bar_date)
            if not bars:
                return None
            market_ts = datetime.combine(bars[-1].bar_date, clock_time(15, 30), tzinfo=IST)
            from app.providers.entitlements import agreement

            if len({bar.bar_date for bar in bars}) != len(bars) or not all(
                start_date <= b.bar_date <= end_date
                and b.volume >= 0
                and 0 < b.low <= min(b.open, b.close) <= max(b.open, b.close) <= b.high
                and math.isfinite(b.high)
                for b in bars
            ):
                return None
            provenance = _delayed_provenance(
                self.name, f"{self.base_url}/historical-candle", market_ts, f"upstox:{key}:{len(bars)}"
            )
            grant = agreement(self.name, symbol, bars[0].bar_date, bars[-1].bar_date)
            if grant:
                provenance.licence = LicenceClass.LICENSED
            return BarSeriesDTO(
                symbol=symbol.upper(), exchange=exchange, interval=interval, bars=bars, provenance=provenance
            )
        except (httpx.HTTPError, ValueError, TypeError, IndexError, KeyError):
            return None


RSS_FEEDS = [
    ("NDTV Profit", "ndtvprofit.com", 2, "https://feeds.feedburner.com/NDTVProfit-Latest"),
    ("The Hindu Business", "thehindu.com", 2, "https://www.thehindu.com/business/markets/feeder/default.rss"),
    ("Moneycontrol", "moneycontrol.com", 2, "https://www.moneycontrol.com/rss/latestnews.xml"),
]


class OpenNewsProvider(NewsProvider):
    name = "open-news-rss"
    mode = ProviderMode.DELAYED

    def __init__(self) -> None:
        pass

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
        return items[:limit]

"""Fixture (DEMO) implementations of every provider interface.

These power the app when no licensed feed is configured. Every DTO is stamped
with ``mode=DEMO`` and ``licence=FIXTURE`` so the UI can never show it as live.
URLs use the reserved ``.invalid`` TLD to guarantee no real citation is implied.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta

from app.core.indian import IST, now_ist, now_utc
from app.core.provenance import (
    DataClass,
    DataQuality,
    LicenceClass,
    Provenance,
    ProviderMode,
    ValidationResult,
)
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
from app.providers.dto import (
    BarDTO,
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
from app.providers.fixtures import data as fx
from app.providers.fixtures.generator import generate_bars, latest_quote_fields

DEMO_HOST = "https://demo.invalid"


def _demo_provenance(
    *,
    provider: str,
    exchange: str,
    market_ts: datetime,
    source_url: str | None = None,
    raw_id: str | None = None,
) -> Provenance:
    return Provenance(
        provider_name=provider,
        mode=ProviderMode.DEMO,
        source_url=source_url,
        exchange_or_institution=exchange,
        retrieved_at=now_utc(),
        market_timestamp=market_ts,
        data_class=DataClass.END_OF_DAY,
        delay_seconds=0,
        licence=LicenceClass.FIXTURE,
        quality=DataQuality.OK,
        validation=ValidationResult.PASSED,
        last_successful_update=now_utc(),
        is_stale=False,
        raw_record_id=raw_id,
    )


def _today_ist() -> date:
    return now_ist().date()


def _eq(symbol: str) -> dict | None:
    for e in fx.EQUITIES:
        if e["symbol"] == symbol.upper():
            return e
    return None


class FixtureMarketDataProvider(MarketDataProvider):
    name = "fixture-market"
    mode = ProviderMode.DEMO

    def health_check(self) -> bool:
        return True

    def get_indices(self, codes: list[str] | None = None) -> list[IndexDTO]:
        end = _today_ist()
        market_ts = datetime.combine(end, time(15, 30), tzinfo=IST)
        out: list[IndexDTO] = []
        for idx in fx.INDICES:
            if codes and idx["code"] not in codes:
                continue
            q = latest_quote_fields(idx["code"], idx["base"], end=end)
            # breadth-ish counts derived deterministically
            fields = latest_quote_fields(idx["code"] + "_breadth", 50, end=end)
            adv = int(25 + (fields["change_pct"]))
            adv = max(0, min(50, adv))
            out.append(
                IndexDTO(
                    code=idx["code"],
                    name=idx["name"],
                    value=q["last_price"],
                    change=q["change"],
                    change_pct=q["change_pct"],
                    open=q["open"],
                    high=q["high"],
                    low=q["low"],
                    prev_close=q["prev_close"],
                    advances=adv,
                    declines=50 - adv,
                    unchanged=0,
                    market_ts=market_ts,
                    provenance=_demo_provenance(
                        provider=self.name,
                        exchange="NSE",
                        market_ts=market_ts,
                        raw_id=f"idx:{idx['code']}:{end.isoformat()}",
                    ),
                )
            )
        return out

    def get_quote(self, symbol: str, exchange: str = "NSE") -> QuoteDTO | None:
        e = _eq(symbol)
        if not e:
            return None
        end = _today_ist()
        market_ts = datetime.combine(end, time(15, 30), tzinfo=IST)
        q = latest_quote_fields(e["symbol"], e["base"], end=end)
        return QuoteDTO(
            symbol=e["symbol"],
            exchange=exchange,
            name=e["name"],
            market_ts=market_ts,
            provenance=_demo_provenance(
                provider=self.name,
                exchange=exchange,
                market_ts=market_ts,
                raw_id=f"q:{e['symbol']}:{end.isoformat()}",
            ),
            **q,
        )

    def get_quotes(self, symbols: list[str], exchange: str = "NSE") -> list[QuoteDTO]:
        out = []
        for s in symbols:
            q = self.get_quote(s, exchange)
            if q:
                out.append(q)
        return out

    def _all_quotes(self) -> list[QuoteDTO]:
        return self.get_quotes([e["symbol"] for e in fx.EQUITIES])

    def get_gainers_losers(self, universe: str = "NIFTY50", limit: int = 5) -> tuple[list[QuoteDTO], list[QuoteDTO]]:
        quotes = sorted(self._all_quotes(), key=lambda q: q.change_pct, reverse=True)
        gainers = [q for q in quotes if q.change_pct > 0][:limit]
        losers = [q for q in quotes if q.change_pct < 0][-limit:]
        losers = sorted(losers, key=lambda q: q.change_pct)
        return gainers, losers

    def get_most_active(self, universe: str = "NIFTY50", limit: int = 5) -> list[QuoteDTO]:
        quotes = self._all_quotes()
        return sorted(quotes, key=lambda q: q.volume or 0, reverse=True)[:limit]

    def get_breadth(self, universe: str = "NIFTY50") -> BreadthDTO:
        quotes = self._all_quotes()
        adv = sum(1 for q in quotes if q.change_pct > 0)
        dec = sum(1 for q in quotes if q.change_pct < 0)
        unch = len(quotes) - adv - dec
        highs = sum(1 for q in quotes if q.week52_high and q.last_price >= q.week52_high * 0.995)
        lows = sum(1 for q in quotes if q.week52_low and q.last_price <= q.week52_low * 1.005)
        end = _today_ist()
        market_ts = datetime.combine(end, time(15, 30), tzinfo=IST)
        return BreadthDTO(
            advances=adv,
            declines=dec,
            unchanged=unch,
            advance_decline_ratio=round(adv / dec, 2) if dec else float(adv),
            new_highs_52w=highs,
            new_lows_52w=lows,
            provenance=_demo_provenance(provider=self.name, exchange="NSE", market_ts=market_ts),
        )

    def get_market_status(self, exchange: str = "NSE") -> MarketStatusDTO:
        now = now_ist()
        as_of_utc = now.astimezone(UTC)
        weekday = now.weekday()
        pre_open = time(9, 0)
        open_t = time(9, 15)
        close_t = time(15, 30)
        state = "closed"
        if weekday < 5:
            if pre_open <= now.time() < open_t:
                state = "pre_open"
            elif open_t <= now.time() <= close_t:
                state = "open"
        # next session: next weekday 09:15 (demo; real calendar is admin-managed)
        nxt = now
        if state in {"open", "pre_open"}:
            next_session_at = None
        else:
            nxt = now + timedelta(days=1)
            while nxt.weekday() >= 5:
                nxt += timedelta(days=1)
            next_session_at = datetime.combine(nxt.date(), open_t, tzinfo=IST).astimezone(UTC)
        return MarketStatusDTO(
            exchange=exchange,
            state=state,
            session_label={"open": "Normal session", "pre_open": "Pre-open", "closed": "Closed"}.get(state, state),
            next_session_at=next_session_at,
            as_of=as_of_utc,
            provenance=_demo_provenance(provider=self.name, exchange=exchange, market_ts=as_of_utc),
        )


class FixtureHistoricalDataProvider(HistoricalDataProvider):
    name = "fixture-historical"
    mode = ProviderMode.DEMO

    def health_check(self) -> bool:
        return True

    def get_bars(
        self,
        symbol: str,
        *,
        exchange: str = "NSE",
        interval: str = "1d",
        start: date | None = None,
        end: date | None = None,
    ) -> BarSeriesDTO | None:
        e = _eq(symbol)
        base = e["base"] if e else None
        if base is None:
            idx = next((i for i in fx.INDICES if i["code"] == symbol.upper()), None)
            base = idx["base"] if idx else None
        if base is None:
            return None
        end = end or _today_ist()
        raw = generate_bars(symbol.upper(), base, end=end, count=260)
        if start:
            raw = [b for b in raw if b["bar_date"] >= start]
        market_ts = datetime.combine(end, time(15, 30), tzinfo=IST)
        return BarSeriesDTO(
            symbol=symbol.upper(),
            exchange=exchange,
            interval=interval,
            bars=[BarDTO(**b) for b in raw],
            provenance=_demo_provenance(
                provider=self.name,
                exchange=exchange,
                market_ts=market_ts,
                raw_id=f"bars:{symbol.upper()}:{interval}:{end.isoformat()}",
            ),
        )


class FixtureCorporateFilingsProvider(CorporateFilingsProvider):
    name = "fixture-filings"
    mode = ProviderMode.DEMO

    def health_check(self) -> bool:
        return True

    def get_filings(self, symbol: str, exchange: str = "NSE") -> list[FilingDTO]:
        e = _eq(symbol)
        if not e:
            return []
        today = _today_ist()
        samples = [
            ("Financial Results", f"{e['name']} - Quarterly results (DEMO)", 3),
            ("Board Meeting", f"{e['name']} - Board meeting intimation (DEMO)", 10),
            ("Corporate Action", f"{e['name']} - Dividend record date (DEMO)", 20),
        ]
        out = []
        for i, (ftype, title, days_ago) in enumerate(samples):
            filed = datetime.combine(today - timedelta(days=days_ago), time(18, 0), tzinfo=IST)
            filed_utc = filed.astimezone(UTC)
            out.append(
                FilingDTO(
                    symbol=e["symbol"],
                    exchange=exchange,
                    filing_type=ftype,
                    title=title,
                    filed_at=filed_utc,
                    source=exchange,
                    external_id=f"DEMO-{e['symbol']}-{i}",
                    document_url=f"{DEMO_HOST}/filings/{e['symbol']}/{i}",
                    summary="Sample filing for demonstration. Not a real exchange filing.",
                    provenance=_demo_provenance(
                        provider=self.name,
                        exchange=exchange,
                        market_ts=filed_utc,
                        source_url=f"{DEMO_HOST}/filings/{e['symbol']}/{i}",
                        raw_id=f"filing:{e['symbol']}:{i}",
                    ),
                )
            )
        return out

    def get_corporate_actions(self, symbol: str, exchange: str = "NSE") -> list[CorporateActionDTO]:
        e = _eq(symbol)
        if not e:
            return []
        today = _today_ist()
        ex = today + timedelta(days=14)
        market_ts = datetime.combine(today, time(15, 30), tzinfo=IST).astimezone(UTC)
        return [
            CorporateActionDTO(
                symbol=e["symbol"],
                exchange=exchange,
                action_type="dividend",
                ex_date=ex,
                record_date=ex + timedelta(days=1),
                amount=round(e["base"] * 0.01, 2),
                description="Interim dividend (DEMO sample)",
                source_url=f"{DEMO_HOST}/ca/{e['symbol']}",
                provenance=_demo_provenance(
                    provider=self.name,
                    exchange=exchange,
                    market_ts=market_ts,
                    source_url=f"{DEMO_HOST}/ca/{e['symbol']}",
                ),
            )
        ]


class FixtureNewsProvider(NewsProvider):
    name = "fixture-news"
    mode = ProviderMode.DEMO

    def health_check(self) -> bool:
        return True

    def get_news(self, *, symbol: str | None = None, limit: int = 50) -> list[NewsDTO]:
        now = now_utc()
        universe = [_eq(symbol)] if symbol and _eq(symbol) else fx.EQUITIES[:6]
        out: list[NewsDTO] = []
        for i, e in enumerate(universe):
            if not e:
                continue
            # Tier-1 primary (exchange filing style) + Tier-2 report referencing it
            pub_t1 = now - timedelta(hours=3 + i)
            out.append(
                NewsDTO(
                    headline=f"{e['name']} files quarterly results with exchange (DEMO)",
                    neutral_summary=(
                        f"{e['name']} submitted its quarterly financial results to the "
                        "exchange. Figures shown are sample/demo data."
                    ),
                    publisher="NSE Corporate Announcements",
                    publisher_domain="nseindia.com",
                    publisher_tier=1,
                    author=None,
                    url=f"{DEMO_HOST}/news/{e['symbol']}/filing-{i}",
                    published_at=pub_t1,
                    retrieved_at=now,
                    event_category="results",
                    symbols=[e["symbol"]],
                    companies=[e["name"]],
                    sectors=[e["sector"]],
                    supporting_documents=[
                        {
                            "title": "Exchange filing (DEMO)",
                            "url": f"{DEMO_HOST}/filings/{e['symbol']}/0",
                            "tier": 1,
                        }
                    ],
                    provenance=_demo_provenance(
                        provider=self.name,
                        exchange="NSE",
                        market_ts=pub_t1,
                        source_url=f"{DEMO_HOST}/news/{e['symbol']}/filing-{i}",
                        raw_id=f"news:{e['symbol']}:t1:{i}",
                    ),
                )
            )
            pub_t2 = now - timedelta(hours=2 + i)
            out.append(
                NewsDTO(
                    headline=f"Analysts weigh in on {e['name']} results (DEMO)",
                    neutral_summary=(
                        f"A financial publication reported on {e['name']}'s results, citing "
                        "the exchange filing. Sample/demo content."
                    ),
                    publisher="Financial Daily (demo)",
                    publisher_domain="demo-financialdaily.example",
                    publisher_tier=2,
                    author="Demo Reporter",
                    url=f"{DEMO_HOST}/news/{e['symbol']}/report-{i}",
                    published_at=pub_t2,
                    retrieved_at=now,
                    event_category="results",
                    symbols=[e["symbol"]],
                    companies=[e["name"]],
                    sectors=[e["sector"]],
                    supporting_documents=[
                        {
                            "title": "Primary exchange filing (DEMO)",
                            "url": f"{DEMO_HOST}/filings/{e['symbol']}/0",
                            "tier": 1,
                        }
                    ],
                    provenance=_demo_provenance(
                        provider=self.name,
                        exchange="NSE",
                        market_ts=pub_t2,
                        source_url=f"{DEMO_HOST}/news/{e['symbol']}/report-{i}",
                        raw_id=f"news:{e['symbol']}:t2:{i}",
                    ),
                )
            )
        return out[:limit]


class FixtureGoldPriceProvider(GoldPriceProvider):
    name = "fixture-gold"
    mode = ProviderMode.DEMO

    def health_check(self) -> bool:
        return True

    def get_prices(self) -> list[GoldPriceDTO]:
        end = _today_ist()
        market_ts = datetime.combine(end, time(15, 30), tzinfo=IST).astimezone(UTC)
        g24 = round(latest_quote_fields("GOLD24", 7400, end=end)["last_price"], 2)
        g22 = round(g24 * 22 / 24, 2)
        silver = round(latest_quote_fields("SILVER", 90, end=end)["last_price"], 2)
        rows = [
            ("gold", "benchmark", "24K", g24),
            ("gold", "benchmark", "22K", g22),
            ("silver", "benchmark", "999", silver),
        ]
        out = []
        for metal, kind, purity, per_g in rows:
            out.append(
                GoldPriceDTO(
                    metal=metal,
                    price_kind=kind,
                    purity=purity,
                    city=None,
                    price_per_gram=per_g,
                    price_per_10g=round(per_g * 10, 2),
                    includes_tax=False,
                    tax_note="Before GST/making charges. Benchmark, not a retail/jeweller price.",
                    market_ts=market_ts,
                    provenance=_demo_provenance(
                        provider=self.name,
                        exchange="IBJA (demo)",
                        market_ts=market_ts,
                        raw_id=f"gold:{metal}:{kind}:{purity}:{end.isoformat()}",
                    ),
                )
            )
        return out


class FixtureFixedDepositProvider(FixedDepositProvider):
    name = "fixture-fd"
    mode = ProviderMode.DEMO

    def health_check(self) -> bool:
        return True

    def get_products(self) -> list[FDProductDTO]:
        verified = now_utc() - timedelta(days=2)
        eff = (now_ist() - timedelta(days=30)).date()
        out = []
        for p in fx.FD_PRODUCTS:
            label = f"{p['tenure_days'] // 365}y" if p["tenure_days"] % 365 == 0 else f"{p['tenure_days']}d"
            out.append(
                FDProductDTO(
                    bank_name=p["bank_name"],
                    bank_category=p["bank_category"],
                    tenure_days=p["tenure_days"],
                    tenure_label=label,
                    general_rate=p["general_rate"],
                    senior_rate=p["senior_rate"],
                    min_deposit=10000,
                    max_deposit=None,
                    effective_date=eff,
                    premature_withdrawal="Penalty of ~1% applies (sample).",
                    payout_frequency="cumulative",
                    compounding="quarterly",
                    dicgc_insured=p["bank_category"] != "NBFC",
                    insurance_note="DICGC insures deposits up to ₹5,00,000 per depositor per bank.",
                    special_conditions="",
                    source_url=f"{DEMO_HOST}/fd/{p['bank_name'].replace(' ', '-').lower()}",
                    last_verified_at=verified,
                    provenance=_demo_provenance(
                        provider=self.name,
                        exchange=p["bank_name"],
                        market_ts=verified,
                        source_url=f"{DEMO_HOST}/fd/{p['bank_name'].replace(' ', '-').lower()}",
                    ),
                )
            )
        return out


class FixtureMacroEconomicDataProvider(MacroEconomicDataProvider):
    name = "fixture-macro"
    mode = ProviderMode.DEMO

    def health_check(self) -> bool:
        return True

    def get_indicators(self) -> list[MacroIndicatorDTO]:
        as_of = (now_ist() - timedelta(days=5)).date()
        market_ts = now_utc()
        out = []
        for m in fx.MACRO:
            out.append(
                MacroIndicatorDTO(
                    code=m["code"],
                    name=m["name"],
                    value=m["value"],
                    unit=m["unit"],
                    as_of=as_of,
                    source="RBI/MoSPI (demo)",
                    source_url=f"{DEMO_HOST}/macro/{m['code']}",
                    provenance=_demo_provenance(
                        provider=self.name,
                        exchange="RBI (demo)",
                        market_ts=market_ts,
                        source_url=f"{DEMO_HOST}/macro/{m['code']}",
                    ),
                )
            )
        return out


class DisabledBrokerProvider(BrokerProvider):
    """No real-money execution. Present so the interface exists and is testable."""

    name = "disabled-broker"
    mode = ProviderMode.DEMO
    supports_real_execution = False

    def health_check(self) -> bool:
        return True

    def is_execution_enabled(self) -> bool:
        return False


class InAppNotificationProvider(NotificationProvider):
    name = "in-app-notifications"
    mode = ProviderMode.DEMO

    def __init__(self) -> None:
        self.sent: list[NotificationDTO] = []

    def health_check(self) -> bool:
        return True

    def send(self, notification: NotificationDTO) -> bool:
        # In demo mode we record notifications in-memory; real channels are adapters.
        self.sent.append(notification)
        return True

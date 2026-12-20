from datetime import date
from types import SimpleNamespace

import numpy as np
import pytest
from app.core.config import DataMode, settings
from app.core.provenance import LicenceClass, Provenance, ProviderMode
from app.ml.models.gradient_boosting import XGBoostModel
from app.providers.dto import BarDTO, BarSeriesDTO
from app.providers.registry import ProviderRegistry, ProviderUnavailable
from app.services import market_data_pipeline as pipeline


def test_four_classes_and_untrained_rejection():
    x = np.arange(80).reshape(40, 2)
    model = XGBoostModel({"n_estimators": 3, "n_jobs": 1})
    with pytest.raises(RuntimeError):
        model.predict(x)
    model.fit(x, np.arange(40) % 4)
    probabilities = model.predict(x)
    assert probabilities.shape == (40, 4)
    np.testing.assert_allclose(probabilities.sum(axis=1), 1, atol=1e-6)


@pytest.mark.parametrize("mode", [DataMode.LIVE, DataMode.DELAYED])
def test_no_fixture_failover(monkeypatch, mode, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(settings, "data_mode", mode)
    monkeypatch.setattr(settings, "broker_access_token", "")
    monkeypatch.setattr(settings, "open_market_enabled", False)
    providers = ProviderRegistry()
    assert providers.historical.get_bars("ABC") is None
    assert not providers.market.health_check()
    with pytest.raises(ProviderUnavailable):
        providers.macro.get_indicators()


def test_snapshot_conflicts_and_isolation(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(settings, "data_mode", DataMode.DELAYED)
    bar = BarDTO(bar_date=date(2024, 1, 1), open=10, low=9, high=12, close=11, adj_close=11)
    series = BarSeriesDTO(symbol="ABC", bars=[bar], provenance=Provenance(provider_name="test"))
    provider = SimpleNamespace(get_bars=lambda *a, **kw: series, name="test", mode=ProviderMode.DELAYED)
    monkeypatch.setattr(pipeline, "get_registry", lambda: SimpleNamespace(historical=provider))

    def capture():
        return pipeline.persist_snapshot(symbols=["ABC"])

    assert capture()["failures"] == ["ABC:source_mismatch"]
    series.provenance = Provenance(
        provider_name="test", mode=ProviderMode.DELAYED, licence=LicenceClass.PERMITTED_DELAYED
    )
    assert capture()["inserted"] == 1
    assert capture()["inserted"] == 0
    series.bars[0].close = 10
    assert capture()["failures"] == ["ABC:conflict:2024-01-01"]
    series.bars[0].low = 12
    assert capture()["failures"] == ["ABC:invalid:2024-01-01"]
    series.bars[0] = bar.model_copy(update={"close": 11, "low": 9})
    assert not capture()["failures"]
    assert pipeline.coverage("abc")["quarantined"] == 2
    assert pipeline.export_history() == 1
    monkeypatch.setattr(settings, "data_mode", DataMode.DEMO)
    assert pipeline.coverage("ABC")["bars"] == 0


def test_purged_calibration(monkeypatch):
    from app.ml import ensemble

    splits = []
    original = ensemble.TimeSeriesSplit.split

    def audit(self, x, *args, **kwargs):
        for train, valid in original(self, x, *args, **kwargs):
            splits.append((train[-1], valid[0]))
            yield train, valid

    monkeypatch.setattr(ensemble.TimeSeriesSplit, "split", audit)
    model = ensemble.CalibratedEnsemble(horizon=5)
    model.fit([[i, i % 3] for i in range(120)], [i % 3 for i in range(120)])
    assert splits and all(end + 5 < start for end, start in splits)
    assert model.is_calibrated
    assert sum(model.predict_proba_one([120, 0])) == pytest.approx(1)


def test_option_chain():
    from app.services.options import summarize

    expiry = date(2026, 1, 1)
    row = {
        "expiry": expiry.isoformat(),
        "strike_price": 100,
        "underlying_key": "IDX",
        "call_options": {"market_data": {"oi": 100, "prev_oi": 130}},
        "put_options": {"market_data": {"oi": 120}},
    }
    result = summarize([row], "IDX", expiry)
    assert result["pcr"] == 1.2
    assert result["strikes"][0]["call"]["change"] == -30
    with pytest.raises(ValueError):
        summarize([row, row], "IDX", expiry)
    del row["put_options"]
    assert summarize([row], "IDX", expiry)["pcr"] is None


def test_source_spans():
    from app.services.ollama_service import verified_citations

    text = "The filing reported annual sales of INR 500."
    result = verified_citations(text, ["annual sales of INR 500"], "filing")[0]
    assert text[result["start"] : result["end"]] == result["quote"]
    with pytest.raises(ValueError):
        verified_citations(text, ["annual sales of INR 600"], "filing")


def test_daily_url(monkeypatch):
    import httpx
    from app.providers.open_sources import BrokerMarketDataProvider

    provider = BrokerMarketDataProvider()
    provider.instrument_keys = {"ABC": "NSE_EQ|KEY"}
    day = date(2024, 1, 1)

    def get(client, url, **kwargs):
        assert url.endswith("/NSE_EQ%7CKEY/days/1/2024-01-01/2024-01-01")
        return httpx.Response(
            200, request=httpx.Request("GET", url), json={"data": {"candles": [[day.isoformat(), 1, 2, 1, 2, 50]]}}
        )

    monkeypatch.setattr(httpx.Client, "get", get)
    result = provider.get_bars("ABC", start=day, end=day)
    assert result.provenance.exchange_or_institution == "Upstox"
    assert result.bars[0].volume == 50


def test_research_models_and_horizon_boundary():
    from app.ml.models.deep_learning import DeepLearningConfig, GRUModel
    from app.ml.research_benchmarks import distribution_benchmark

    rng = np.random.default_rng(33)
    x = rng.normal(size=(100, 4))
    fm = SimpleNamespace(rows=x, closes=np.exp(x[:, 0] / 100))
    with pytest.raises(ValueError):
        distribution_benchmark(fm, range(75), range(78, 95), 5)
    results = distribution_benchmark(fm, range(70), range(78, 95), 5)
    assert 0 <= results["quantile_returns"]["coverage_90"] <= 1
    assert results["isolation_forest"]["test_rows"] == 17
    model = GRUModel(DeepLearningConfig(epochs=1, sequence_length=5, hidden_size=8))
    seq = x.reshape(20, 5, 4)
    model.fit(seq, np.arange(20) % 3, verbose=False)
    np.testing.assert_allclose(model.predict(seq).sum(axis=1), 1, atol=1e-6)


def test_static_research_route_precedes_symbol():
    from app.api.routers.forecast import router

    paths = [route.path for route in router.routes]
    assert paths.index("/research-status") < paths.index("/{symbol}")


def test_exchange_files(tmp_path, monkeypatch):
    from app.services.exchange_reports import Report

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(settings, "data_mode", DataMode.DELAYED)
    file = tmp_path / "daily.csv"
    file.write_text("SYMBOL,SERIES,OPEN,HIGH,LOW,CLOSE,TOTTRDQTY,TIMESTAMP\nABC,EQ,1,4,1,2,50,2024-01-01\n")
    assert Report(file, "NSE").stage()["inserted"] == 1
    file.write_text("TckrSymb,Src,OpnPric,HghPric,LwPric,ClsPric,TtlTradgVol,TradDt\nABC,BSE,1,4,1,3,55,2024-01-01\n")
    assert Report(file, "BSE").stage()["inserted"] == 1
    assert pipeline.coverage("ABC", "BSE")["bars"] == 1
    assert pipeline.coverage("ABC")["quarantined"] == 0
    with pytest.raises(ValueError):
        Report(file, "NSE")
    monkeypatch.setattr(settings, "data_mode", DataMode.DEMO)
    with pytest.raises(ValueError):
        Report(file, "BSE").stage()


def test_intraday_resume(tmp_path, monkeypatch):
    from app.providers.open_sources import BrokerMarketDataProvider
    from app.services import intraday

    monkeypatch.chdir(tmp_path)
    broker = BrokerMarketDataProvider()
    broker.instrument_keys = {"ABC": "NSE_EQ|KEY"}
    monkeypatch.setattr(intraday, "get_registry", lambda: SimpleNamespace(historical=broker))
    monkeypatch.setattr(intraday.time, "sleep", lambda seconds: None)
    calls = []

    def windows(symbol, start, end, interval):
        calls.append(start)
        yield start, end, [[f"{start}T09:15:00+05:30", 10, 12, 9, 11, 100, 0]]

    monkeypatch.setattr(broker, "candle_windows", windows)
    for _ in range(2):
        intraday.capture("ABC", "5m", date(2024, 1, 1), date(2024, 1, 31))
    assert len(calls) == 2
    assert len(list(tmp_path.rglob("*.parquet"))) == 2


def test_daily_windows_cover_range_once(monkeypatch):
    import httpx
    from app.providers.open_sources import BrokerMarketDataProvider

    def get(client, url, **kwargs):
        return httpx.Response(200, request=httpx.Request("GET", url), json={"data": {"candles": []}})

    monkeypatch.setattr(httpx.Client, "get", get)
    provider = BrokerMarketDataProvider()
    provider.instrument_keys = {"ABC": "NSE_EQ|ABC"}
    start, end = date(2001, 1, 1), date(2025, 12, 31)
    windows = list(provider.candle_windows("ABC", start, end, "1d"))
    assert len(windows) == 3
    assert windows[0][0] == start and windows[-1][1] == end
    assert all((b - a).days < 3650 for a, b, _ in windows)
    assert all((windows[i + 1][0] - windows[i][1]).days == 1 for i in range(2))


def test_upstox_quote_contract(monkeypatch):
    import httpx
    from app.providers.open_sources import BrokerMarketDataProvider

    provider = BrokerMarketDataProvider()
    provider.instrument_keys = {"ABC": "NSE_EQ|ABC"}
    quote = {
        "instrument_token": "NSE_EQ|ABC",
        "last_price": 101,
        "ohlc": {"close": 100},
        "timestamp": "2024-01-01T12:30:00+05:30",
    }

    def get(client, url, **kwargs):
        assert url == "https://api.upstox.com/v2/market-quote/quotes"
        return httpx.Response(200, request=httpx.Request("GET", url), json={"data": {"ABC": quote}})

    monkeypatch.setattr(httpx.Client, "get", get)
    result = provider.get_quote("ABC")
    assert result.change == 1 and result.provenance.is_stale
    del quote["timestamp"]
    assert provider.get_quote("ABC") is None

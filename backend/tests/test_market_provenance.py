from app.core.provenance import ProviderMode
from app.providers.open_sources import OpenMarketDataProvider
from app.providers.registry import get_registry


def test_indices_are_labelled_demo(client):
    r = client.get("/api/market/indices")
    assert r.status_code == 200
    data = r.json()
    assert len(data) >= 5
    codes = {i["code"] for i in data}
    assert {"NIFTY50", "SENSEX", "BANKNIFTY", "NIFTYIT", "NIFTYMIDCAP"}.issubset(codes)
    for idx in data:
        assert idx["provenance"]["mode"] == "DEMO"
        assert idx["provenance"]["licence"] == "fixture"
        # NEVER labelled as real-time in demo
        assert idx["provenance"]["data_class"] != "real_time"


def test_quote_and_movers(client):
    r = client.get("/api/market/quote/RELIANCE")
    assert r.status_code == 200
    assert r.json()["symbol"] == "RELIANCE"

    r = client.get("/api/market/movers")
    body = r.json()
    assert "gainers" in body and "losers" in body and "most_active" in body


def test_heatmap_has_sectors(client):
    r = client.get("/api/market/heatmap")
    body = r.json()
    assert len(body["sectors"]) >= 1
    assert body["provenance"]["mode"] == "DEMO"


def test_unknown_quote_404(client):
    assert client.get("/api/market/quote/NOTASYMBOL").status_code == 404


def test_provenance_display_label_never_says_live_in_demo():
    reg = get_registry()
    q = reg.market.get_quote("TCS")
    assert q.provenance.mode == ProviderMode.DEMO
    assert "LIVE" not in q.provenance.display_label
    assert "DEMO" in q.provenance.display_label


def test_deterministic_fixture_quotes():
    reg = get_registry()
    a = reg.market.get_quote("TCS").last_price
    b = reg.market.get_quote("TCS").last_price
    assert a == b  # reproducible


def test_precious_metal_proxies_map_to_comex_futures_symbols():
    provider = OpenMarketDataProvider()
    assert provider._symbol("GOLD") == "GC=F"
    assert provider._symbol("SILVER") == "SI=F"

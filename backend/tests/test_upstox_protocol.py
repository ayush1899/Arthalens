import json
from datetime import UTC, datetime
from urllib.parse import urlsplit

import pytest
from app.providers.upstox_auth import callback_code, expiry
from app.providers.upstox_feed import decode, subscription


def test_callback():
    redirect = urlsplit("http://127.0.0.1:18744/callback")
    for path in [
        "/callback?code=a",
        "/callback?code=a&state=no",
        "/bad?code=a&state=yes",
        "/callback?state=yes&code=a&code=b",
    ]:
        assert callback_code(path, redirect, "yes") is None
    assert callback_code("/callback?code=a&state=yes", redirect, "yes") == "a"


def test_expiry():
    assert expiry(datetime(2025, 5, 1, 21, tzinfo=UTC)) == datetime(2025, 5, 1, 22, tzinfo=UTC)
    assert expiry(datetime(2025, 5, 1, 23, tzinfo=UTC)) == datetime(2025, 5, 2, 22, tzinfo=UTC)


def test_wire_format():
    payload = subscription(["NSE_EQ|A", "NSE_EQ|A"])
    assert isinstance(payload, bytes)
    assert json.loads(payload)["data"] == {"mode": "ltpc", "instrumentKeys": ["NSE_EQ|A"]}
    with pytest.raises(ValueError):
        subscription([])


def test_decode():
    proto = pytest.importorskip("upstox_client.feeder.proto.MarketDataFeedV3_pb2")
    frame = proto.FeedResponse()
    item = frame.feeds["ABC"].ltpc
    item.ltt = 1735689600000
    item.ltp = 201
    item.cp = 200
    assert list(decode(frame.SerializeToString())) == [("ABC", 201, 200, datetime(2025, 1, 1, tzinfo=UTC))]

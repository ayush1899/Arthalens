"""Wire format for the read-only Upstox LTPC feed."""

import json
import math
from datetime import UTC, datetime
from uuid import uuid4


def subscription(keys):
    if not keys or len(keys) > 5000:
        raise ValueError("Expected 1 to 5000 LTPC instruments")
    return json.dumps(
        {
            "guid": uuid4().hex,
            "method": "sub",
            "data": {"mode": "ltpc", "instrumentKeys": list(dict.fromkeys(keys))},
        }
    ).encode()


def decode(message):
    from upstox_client.feeder.proto.MarketDataFeedV3_pb2 import FeedResponse

    if not isinstance(message, bytes):
        raise ValueError("Expected a binary protobuf frame")
    response = FeedResponse.FromString(message)
    for key, feed in response.feeds.items():
        fields = feed.ltpc
        if fields.ltt <= 0 or not all(math.isfinite(p) and p > 0 for p in (fields.ltp, fields.cp)):
            continue
        yield key, fields.ltp, fields.cp, datetime.fromtimestamp(fields.ltt / 1000, UTC)

"""Forward-adjust prices using only actions published by the session close."""

import json
import math
from collections import defaultdict
from contextlib import closing
from datetime import datetime, time

from app.core.indian import IST
from app.services.intelligence import connect


def adjusted(bars, actions):
    # A correction changes the factor only from its own publication onward.
    timeline = sorted(actions, key=lambda row: max(row["published"], row["effective"]))
    cursor = 0
    factors = {}
    result = []
    for bar in bars:
        at = datetime.combine(bar["bar_date"], time(15, 30), tzinfo=IST)
        while cursor < len(timeline):
            event = timeline[cursor]
            if max(event["published"], event["effective"]) > at:
                break
            factors[(event["metric"], event["effective"])] = event["value"]
            cursor += 1
        factor = math.prod(factors.values())
        if factor <= 0 or not math.isfinite(factor):
            raise ValueError("Invalid share conversion ratio")
        result.append(
            {
                **bar,
                **{field: bar[field] * factor for field in ("open", "high", "low", "close")},
                "volume": bar["volume"] / factor,
            }
        )
    return result


def action_history():
    result = defaultdict(list)
    with closing(connect()) as db:
        for (payload,) in db.execute("SELECT payload FROM facts WHERE kind='actions' AND metric IN ('split','bonus')"):
            row = json.loads(payload)
            row["effective"] = datetime.fromisoformat(row["effective"]).replace(tzinfo=IST)
            row["published"] = datetime.fromisoformat(row["published"])
            result[row["security_id"]].append(row)
    return result

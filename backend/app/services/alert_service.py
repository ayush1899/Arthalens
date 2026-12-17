"""Alert evaluation. Price/volume alerts are evaluated against current quotes;
filing/news/risk alerts are evaluated by the worker against ingested data."""

from __future__ import annotations

from app.models.portfolio import Alert
from app.providers.registry import get_registry

_OPS = {
    ">": lambda a, b: a > b,
    ">=": lambda a, b: a >= b,
    "<": lambda a, b: a < b,
    "<=": lambda a, b: a <= b,
}


def evaluate_alert(alert: Alert) -> tuple[bool, dict]:
    cond = alert.condition or {}
    op = cond.get("op", ">")
    field = cond.get("field", "last_price")
    target = cond.get("value")
    if target is None or op not in _OPS:
        return False, {"reason": "invalid_condition"}

    if alert.alert_type in {"price", "volume"}:
        quote = get_registry().market.get_quote(alert.symbol, alert.exchange)
        if not quote:
            return False, {"reason": "no_quote"}
        current = getattr(quote, field, None)
        if current is None:
            return False, {"reason": f"unknown_field:{field}"}
        triggered = _OPS[op](float(current), float(target))
        return triggered, {
            "field": field,
            "current": float(current),
            "op": op,
            "target": float(target),
            "provenance": quote.provenance.model_dump(mode="json"),
        }

    # filing/news/risk alerts require ingested context (worker-evaluated)
    return False, {"reason": "evaluated_by_worker"}

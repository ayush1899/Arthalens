"""India-specific formatting and time helpers.

Centralised so both API responses and tests share one implementation of IST
timestamps and lakh/crore money formatting.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone, tzinfo
from decimal import ROUND_HALF_UP, Decimal

# India Standard Time is a fixed UTC+05:30 offset (no DST).
IST: tzinfo = timezone(timedelta(hours=5, minutes=30), "IST")


def now_utc() -> datetime:
    return datetime.now(UTC)


def now_ist() -> datetime:
    return datetime.now(IST)


def to_ist(dt: datetime) -> datetime:
    """Convert any datetime to IST. Naive datetimes are assumed to be UTC."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(IST)


def ist_isoformat(dt: datetime) -> str:
    return to_ist(dt).isoformat()


def format_inr(amount: float | Decimal | int, *, paise: bool = True) -> str:
    """Format a number using the Indian grouping system (lakh/crore).

    Example: 1234567.5 -> '₹12,34,567.50'
    """
    dec = Decimal(str(amount))
    quant = Decimal("0.01") if paise else Decimal("1")
    dec = dec.quantize(quant, rounding=ROUND_HALF_UP)
    sign = "-" if dec < 0 else ""
    dec = abs(dec)
    int_part, _, frac_part = str(dec).partition(".")

    if len(int_part) <= 3:
        grouped = int_part
    else:
        head = int_part[:-3]
        tail = int_part[-3:]
        # group the head in pairs from the right
        pairs: list[str] = []
        while len(head) > 2:
            pairs.insert(0, head[-2:])
            head = head[:-2]
        if head:
            pairs.insert(0, head)
        grouped = ",".join(pairs) + "," + tail

    result = f"₹{sign}{grouped}"
    if paise:
        result += f".{frac_part or '00'}"
    return result


def humanize_inr(amount: float | Decimal | int) -> str:
    """Compact Indian representation: lakh (1e5) and crore (1e7)."""
    dec = Decimal(str(amount))
    sign = "-" if dec < 0 else ""
    dec = abs(dec)
    crore = Decimal("10000000")
    lakh = Decimal("100000")
    if dec >= crore:
        return f"₹{sign}{(dec / crore).quantize(Decimal('0.01'))} Cr"
    if dec >= lakh:
        return f"₹{sign}{(dec / lakh).quantize(Decimal('0.01'))} L"
    return format_inr(dec if sign == "" else -dec)

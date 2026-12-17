"""Baseline predictors the main model must beat out-of-sample to be deployed."""

from __future__ import annotations

# class indices: 0 down, 1 up, 2 neutral


def buy_and_hold_proba() -> list[float]:
    """Always predicts 'up' (direction of a long-only hold)."""
    return [0.0, 1.0, 0.0]


def no_change_proba() -> list[float]:
    """Predicts no move -> neutral."""
    return [0.0, 0.0, 1.0]


def historical_frequency_proba(y_train: list[int]) -> list[float]:
    n = len(y_train)
    if n == 0:
        return [1 / 3, 1 / 3, 1 / 3]
    counts = [y_train.count(c) for c in (0, 1, 2)]
    return [c / n for c in counts]


def moving_average_proba(close: float, sma: float) -> list[float]:
    """Trend-following: up if price above its moving average, else down."""
    if sma <= 0:
        return [0.0, 0.0, 1.0]
    if close > sma:
        return [0.2, 0.8, 0.0]
    return [0.8, 0.2, 0.0]

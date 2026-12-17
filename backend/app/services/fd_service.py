"""Fixed-deposit calculators and risk-aware ranking.

All financial math is covered by unit tests with known examples. Ranking never
uses headline rate alone - safety, liquidity and insurance factor in.
"""

from __future__ import annotations

from dataclasses import dataclass

_COMPOUNDING_FREQ = {
    "monthly": 12,
    "quarterly": 4,
    "half_yearly": 2,
    "annual": 1,
    "cumulative": 4,  # convention: cumulative FDs compound quarterly
}

# relative liquidity score by institution category (higher = safer/more liquid)
_CATEGORY_SAFETY = {
    "PSU": 1.0,
    "private": 0.9,
    "SFB": 0.75,
    "coop": 0.6,
    "NBFC": 0.5,
}

DICGC_LIMIT = 500000.0


@dataclass
class FDResult:
    principal: float
    maturity_amount: float
    interest: float
    effective_annual_yield: float


def compound_maturity(
    principal: float, annual_rate_pct: float, tenure_days: int, compounding: str = "quarterly"
) -> FDResult:
    n = _COMPOUNDING_FREQ.get(compounding, 4)
    r = annual_rate_pct / 100.0
    t = tenure_days / 365.0
    amount = principal * (1 + r / n) ** (n * t)
    interest = amount - principal
    eay = ((1 + r / n) ** n - 1) * 100
    return FDResult(
        principal=round(principal, 2),
        maturity_amount=round(amount, 2),
        interest=round(interest, 2),
        effective_annual_yield=round(eay, 4),
    )


def simple_maturity(principal: float, annual_rate_pct: float, tenure_days: int) -> FDResult:
    r = annual_rate_pct / 100.0
    t = tenure_days / 365.0
    interest = principal * r * t
    amount = principal + interest
    return FDResult(
        principal=round(principal, 2),
        maturity_amount=round(amount, 2),
        interest=round(interest, 2),
        effective_annual_yield=round(annual_rate_pct, 4),
    )


def periodic_payout(principal: float, annual_rate_pct: float, frequency: str) -> float:
    """Non-cumulative payout per period (interest paid out, not compounded)."""
    n = _COMPOUNDING_FREQ.get(frequency, 4)
    return round(principal * (annual_rate_pct / 100.0) / n, 2)


def post_tax_interest(interest: float, tax_slab_pct: float) -> float:
    return round(interest * (1 - tax_slab_pct / 100.0), 2)


def inflation_adjusted_value(nominal_value: float, inflation_pct: float, tenure_days: int) -> float:
    t = tenure_days / 365.0
    real = nominal_value / ((1 + inflation_pct / 100.0) ** t)
    return round(real, 2)


def laddering_plan(total_amount: float, rungs: int, base_rate_pct: float) -> list[dict]:
    """Split capital across tenures (1..rungs years) to balance liquidity and yield."""
    rungs = max(1, min(rungs, 10))
    per = total_amount / rungs
    plan = []
    for year in range(1, rungs + 1):
        rate = base_rate_pct + 0.1 * (year - 1)  # demo: longer tenor, modestly higher
        res = compound_maturity(per, rate, year * 365, "quarterly")
        plan.append(
            {
                "tenure_years": year,
                "amount": round(per, 2),
                "assumed_rate_pct": round(rate, 3),
                "maturity_amount": res.maturity_amount,
            }
        )
    return plan


def rank_score(
    *,
    rate_pct: float,
    max_rate_in_set: float,
    category: str,
    dicgc_insured: bool,
    deposit_amount: float,
    premature_penalty_pct: float = 1.0,
) -> dict:
    """Composite score (0..1). Rate is only one input; safety and insurance matter."""
    rate_component = (rate_pct / max_rate_in_set) if max_rate_in_set else 0.0
    safety_component = _CATEGORY_SAFETY.get(category, 0.5)
    insurance_component = 1.0 if (dicgc_insured and deposit_amount <= DICGC_LIMIT) else (0.6 if dicgc_insured else 0.2)
    penalty_component = max(0.0, 1.0 - premature_penalty_pct / 5.0)

    score = 0.45 * rate_component + 0.30 * safety_component + 0.20 * insurance_component + 0.05 * penalty_component
    return {
        "score": round(score, 4),
        "components": {
            "rate": round(rate_component, 3),
            "safety": round(safety_component, 3),
            "insurance": round(insurance_component, 3),
            "penalty": round(penalty_component, 3),
        },
        "insured_fully": deposit_amount <= DICGC_LIMIT and dicgc_insured,
        "uninsured_amount": round(max(0.0, deposit_amount - DICGC_LIMIT), 2) if dicgc_insured else deposit_amount,
    }

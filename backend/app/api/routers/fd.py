"""Fixed-deposit comparison and calculators."""

from __future__ import annotations

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.providers.registry import get_registry
from app.services import fd_service

router = APIRouter()


@router.get("/products")
def products(
    tenure_days: int | None = Query(default=None),
    category: str | None = None,
    senior: bool = False,
    amount: float = Query(default=100000, gt=0),
    tax_slab: float = Query(default=30.0, ge=0, le=50),
) -> dict:
    items = get_registry().fd.get_products()
    if tenure_days:
        items = [p for p in items if p.tenure_days == tenure_days]
    if category:
        items = [p for p in items if p.bank_category == category]

    max_rate = max(
        ((p.senior_rate if senior and p.senior_rate else p.general_rate) for p in items),
        default=0.0,
    )
    rows = []
    for p in items:
        rate = p.senior_rate if senior and p.senior_rate else p.general_rate
        maturity = fd_service.compound_maturity(amount, rate, p.tenure_days, p.compounding)
        ranking = fd_service.rank_score(
            rate_pct=rate,
            max_rate_in_set=max_rate,
            category=p.bank_category,
            dicgc_insured=p.dicgc_insured,
            deposit_amount=amount,
        )
        post_tax = fd_service.post_tax_interest(maturity.interest, tax_slab)
        rows.append(
            {
                **p.model_dump(mode="json"),
                "applied_rate": rate,
                "maturity_amount": maturity.maturity_amount,
                "interest": maturity.interest,
                "post_tax_interest": post_tax,
                "effective_annual_yield": maturity.effective_annual_yield,
                "ranking": ranking,
            }
        )
    rows.sort(key=lambda r: r["ranking"]["score"], reverse=True)
    return {
        "count": len(rows),
        "assumptions": {
            "amount": amount,
            "tax_slab_pct": tax_slab,
            "senior_citizen": senior,
            "ranking_note": (
                "Ranked by a composite of rate, institution safety, DICGC insurance "
                "coverage and premature-withdrawal penalty - not by headline rate alone."
            ),
            "dicgc_limit": fd_service.DICGC_LIMIT,
        },
        "items": rows,
    }


class CalcRequest(BaseModel):
    principal: float = Field(gt=0)
    annual_rate_pct: float = Field(gt=0, le=20)
    tenure_days: int = Field(gt=0, le=3650)
    compounding: str = "quarterly"
    method: str = "compound"  # compound|simple
    tax_slab_pct: float = Field(default=30.0, ge=0, le=50)
    inflation_pct: float = Field(default=5.0, ge=0, le=20)


@router.post("/calculate")
def calculate(req: CalcRequest) -> dict:
    if req.method == "simple":
        res = fd_service.simple_maturity(req.principal, req.annual_rate_pct, req.tenure_days)
    else:
        res = fd_service.compound_maturity(req.principal, req.annual_rate_pct, req.tenure_days, req.compounding)
    post_tax_int = fd_service.post_tax_interest(res.interest, req.tax_slab_pct)
    real_value = fd_service.inflation_adjusted_value(res.maturity_amount, req.inflation_pct, req.tenure_days)
    return {
        "principal": res.principal,
        "maturity_amount": res.maturity_amount,
        "interest": res.interest,
        "effective_annual_yield": res.effective_annual_yield,
        "post_tax_interest": post_tax_int,
        "post_tax_maturity": round(res.principal + post_tax_int, 2),
        "inflation_adjusted_maturity": real_value,
        "monthly_payout_if_noncumulative": fd_service.periodic_payout(req.principal, req.annual_rate_pct, "monthly"),
        "quarterly_payout_if_noncumulative": fd_service.periodic_payout(
            req.principal, req.annual_rate_pct, "quarterly"
        ),
        "assumptions": {
            "tax_slab_pct": req.tax_slab_pct,
            "inflation_pct": req.inflation_pct,
            "compounding": req.compounding,
            "note": "Indicative only. Verify actual rates and rules with the bank.",
        },
    }


@router.get("/ladder")
def ladder(
    total_amount: float = Query(default=500000, gt=0),
    rungs: int = Query(default=5, ge=1, le=10),
    base_rate_pct: float = Query(default=6.8, gt=0, le=20),
) -> dict:
    plan = fd_service.laddering_plan(total_amount, rungs, base_rate_pct)
    return {
        "total_amount": total_amount,
        "rungs": rungs,
        "plan": plan,
        "total_maturity": round(sum(p["maturity_amount"] for p in plan), 2),
        "note": "Laddering balances liquidity and reinvestment risk across tenures.",
    }

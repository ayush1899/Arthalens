"""Financial-calculation unit tests with known examples (Indian formatting, FD, paper)."""

import math
from datetime import date

from app.core.indian import IST, format_inr, humanize_inr, to_ist
from app.services import fd_service, paper_service
from app.services.portfolio_service import xirr


# ---------------- Indian number formatting ----------------
def test_format_inr_lakh_crore_grouping():
    assert format_inr(1234567.5) == "₹12,34,567.50"
    assert format_inr(100) == "₹100.00"
    assert format_inr(-5000) == "₹-5,000.00"


def test_humanize_inr():
    assert humanize_inr(15000000).endswith("Cr")
    assert humanize_inr(250000).endswith("L")


def test_ist_offset():
    import datetime as dt

    sample = dt.datetime(2024, 1, 1, 0, 0, tzinfo=dt.UTC)
    ist = to_ist(sample)
    assert ist.utcoffset() == dt.timedelta(hours=5, minutes=30)
    assert IST.utcoffset(None) == dt.timedelta(hours=5, minutes=30)


# ---------------- FD calculators ----------------
def test_compound_maturity_known_value():
    res = fd_service.compound_maturity(100000, 7.0, 365, "quarterly")
    # 100000 * (1 + 0.07/4)^4 = 107185.90
    assert math.isclose(res.maturity_amount, 107185.90, rel_tol=1e-4)
    assert math.isclose(res.interest, 7185.90, rel_tol=1e-3)


def test_simple_maturity_known_value():
    res = fd_service.simple_maturity(100000, 7.0, 365)
    assert math.isclose(res.maturity_amount, 107000.0, rel_tol=1e-6)


def test_post_tax_and_inflation():
    assert fd_service.post_tax_interest(1000, 30) == 700.0
    real = fd_service.inflation_adjusted_value(107000, 5.0, 365)
    assert real < 107000


def test_fd_ranking_not_rate_alone():
    """A slightly lower-rate PSU bank can outrank a higher-rate NBFC due to safety."""
    psu = fd_service.rank_score(
        rate_pct=7.0, max_rate_in_set=7.5, category="PSU", dicgc_insured=True, deposit_amount=100000
    )
    nbfc = fd_service.rank_score(
        rate_pct=7.5, max_rate_in_set=7.5, category="NBFC", dicgc_insured=False, deposit_amount=100000
    )
    assert psu["score"] > nbfc["score"]


def test_dicgc_uninsured_flagged():
    r = fd_service.rank_score(
        rate_pct=7.0,
        max_rate_in_set=7.0,
        category="private",
        dicgc_insured=True,
        deposit_amount=800000,
    )
    assert r["insured_fully"] is False
    assert r["uninsured_amount"] == 300000.0


# ---------------- Paper trading math ----------------
def test_charges_known_values():
    ch = paper_service.compute_charges("buy", 10, 100)  # turnover 1000
    assert math.isclose(ch.stt, 1.0, rel_tol=1e-6)
    assert math.isclose(ch.stamp_duty, 0.15, rel_tol=1e-6)
    assert ch.brokerage == 0.0  # zero delivery brokerage
    assert ch.total > 0


def test_market_order_slippage_direction():
    buy = paper_service.apply_slippage("buy", 100.0, "market")
    sell = paper_service.apply_slippage("sell", 100.0, "market")
    assert buy > 100.0 and sell < 100.0


def test_partial_fill_for_large_market_order():
    plan = paper_service.simulate_fill("buy", "market", 200, None, 100.0)
    assert plan.status == "partial"
    assert len(plan.fills) == 2
    assert sum(q for q, _ in plan.fills) == 200


def test_limit_order_resting():
    plan = paper_service.simulate_fill("buy", "limit", 10, 90.0, 100.0)
    assert plan.status == "pending"
    plan2 = paper_service.simulate_fill("buy", "limit", 10, 110.0, 100.0)
    assert plan2.status == "filled"


# ---------------- XIRR ----------------
def test_xirr_known_10pct():
    cfs = [(date(2021, 1, 1), -100000.0), (date(2022, 1, 1), 110000.0)]
    r = xirr(cfs)
    assert r is not None
    assert math.isclose(r, 0.10, abs_tol=0.005)

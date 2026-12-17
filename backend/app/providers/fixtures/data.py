"""Deterministic DEMO universe.

Company names and sectors are public facts, used only to make the demo feel
realistic. ALL prices, fundamentals, news and rates generated here are sample
fixtures - never real market data and never labelled as such. ISINs are omitted
(set to None) so no real security identifier is implied.
"""

from __future__ import annotations

# (symbol, company name, sector, industry, approx base price for the demo walk)
EQUITIES: list[dict] = [
    {
        "symbol": "RELIANCE",
        "name": "Reliance Industries Ltd",
        "sector": "Energy",
        "industry": "Refineries",
        "base": 1250.0,
    },
    {
        "symbol": "TCS",
        "name": "Tata Consultancy Services Ltd",
        "sector": "IT",
        "industry": "IT Services",
        "base": 4100.0,
    },
    {
        "symbol": "HDFCBANK",
        "name": "HDFC Bank Ltd",
        "sector": "Financial Services",
        "industry": "Private Bank",
        "base": 1700.0,
    },
    {"symbol": "INFY", "name": "Infosys Ltd", "sector": "IT", "industry": "IT Services", "base": 1850.0},
    {
        "symbol": "ICICIBANK",
        "name": "ICICI Bank Ltd",
        "sector": "Financial Services",
        "industry": "Private Bank",
        "base": 1250.0,
    },
    {
        "symbol": "SBIN",
        "name": "State Bank of India",
        "sector": "Financial Services",
        "industry": "Public Bank",
        "base": 820.0,
    },
    {
        "symbol": "BHARTIARTL",
        "name": "Bharti Airtel Ltd",
        "sector": "Telecom",
        "industry": "Telecom Services",
        "base": 1600.0,
    },
    {"symbol": "ITC", "name": "ITC Ltd", "sector": "FMCG", "industry": "Diversified FMCG", "base": 470.0},
    {
        "symbol": "LT",
        "name": "Larsen & Toubro Ltd",
        "sector": "Construction",
        "industry": "Engineering",
        "base": 3600.0,
    },
    {
        "symbol": "HINDUNILVR",
        "name": "Hindustan Unilever Ltd",
        "sector": "FMCG",
        "industry": "Household Products",
        "base": 2400.0,
    },
    {
        "symbol": "KOTAKBANK",
        "name": "Kotak Mahindra Bank Ltd",
        "sector": "Financial Services",
        "industry": "Private Bank",
        "base": 1750.0,
    },
    {
        "symbol": "AXISBANK",
        "name": "Axis Bank Ltd",
        "sector": "Financial Services",
        "industry": "Private Bank",
        "base": 1100.0,
    },
    {
        "symbol": "MARUTI",
        "name": "Maruti Suzuki India Ltd",
        "sector": "Automobile",
        "industry": "Passenger Cars",
        "base": 11000.0,
    },
    {
        "symbol": "SUNPHARMA",
        "name": "Sun Pharmaceutical Industries Ltd",
        "sector": "Healthcare",
        "industry": "Pharmaceuticals",
        "base": 1750.0,
    },
    {
        "symbol": "TATAMOTORS",
        "name": "Tata Motors Ltd",
        "sector": "Automobile",
        "industry": "Commercial Vehicles",
        "base": 780.0,
    },
    {"symbol": "WIPRO", "name": "Wipro Ltd", "sector": "IT", "industry": "IT Services", "base": 300.0},
    {
        "symbol": "ASIANPAINT",
        "name": "Asian Paints Ltd",
        "sector": "Consumer Durables",
        "industry": "Paints",
        "base": 2300.0,
    },
    {
        "symbol": "TITAN",
        "name": "Titan Company Ltd",
        "sector": "Consumer Durables",
        "industry": "Jewellery & Watches",
        "base": 3300.0,
    },
    {"symbol": "ULTRACEMCO", "name": "UltraTech Cement Ltd", "sector": "Cement", "industry": "Cement", "base": 11500.0},
    {"symbol": "NTPC", "name": "NTPC Ltd", "sector": "Power", "industry": "Power Generation", "base": 360.0},
]

# index_code -> (display name, base value, constituent universe tag)
INDICES: list[dict] = [
    {"code": "NIFTY50", "name": "NIFTY 50", "base": 24000.0},
    {"code": "SENSEX", "name": "S&P BSE SENSEX", "base": 79000.0},
    {"code": "BANKNIFTY", "name": "NIFTY Bank", "base": 51000.0},
    {"code": "NIFTYIT", "name": "NIFTY IT", "base": 43000.0},
    {"code": "NIFTYMIDCAP", "name": "NIFTY Midcap 100", "base": 57000.0},
]

SECTORS: list[str] = sorted({e["sector"] for e in EQUITIES})

# Bank FD demo rates (sample; clearly labelled). Rates are illustrative only.
FD_PRODUCTS: list[dict] = [
    {
        "bank_name": "State Bank of India",
        "bank_category": "PSU",
        "tenure_days": 365,
        "general_rate": 6.80,
        "senior_rate": 7.30,
    },
    {
        "bank_name": "State Bank of India",
        "bank_category": "PSU",
        "tenure_days": 730,
        "general_rate": 7.00,
        "senior_rate": 7.50,
    },
    {
        "bank_name": "HDFC Bank",
        "bank_category": "private",
        "tenure_days": 365,
        "general_rate": 6.60,
        "senior_rate": 7.10,
    },
    {
        "bank_name": "HDFC Bank",
        "bank_category": "private",
        "tenure_days": 730,
        "general_rate": 7.00,
        "senior_rate": 7.50,
    },
    {
        "bank_name": "ICICI Bank",
        "bank_category": "private",
        "tenure_days": 365,
        "general_rate": 6.70,
        "senior_rate": 7.20,
    },
    {
        "bank_name": "Bank of Baroda",
        "bank_category": "PSU",
        "tenure_days": 365,
        "general_rate": 6.85,
        "senior_rate": 7.35,
    },
    {
        "bank_name": "AU Small Finance Bank",
        "bank_category": "SFB",
        "tenure_days": 365,
        "general_rate": 7.25,
        "senior_rate": 7.75,
    },
    {
        "bank_name": "AU Small Finance Bank",
        "bank_category": "SFB",
        "tenure_days": 730,
        "general_rate": 7.50,
        "senior_rate": 8.00,
    },
]

# Macro indicators (sample values, clearly labelled). Not official figures.
MACRO: list[dict] = [
    {"code": "repo_rate", "name": "RBI Repo Rate", "value": 6.50, "unit": "%"},
    {"code": "crr", "name": "Cash Reserve Ratio", "value": 4.50, "unit": "%"},
    {"code": "cpi_yoy", "name": "CPI Inflation (YoY)", "value": 5.10, "unit": "%"},
    {"code": "wpi_yoy", "name": "WPI Inflation (YoY)", "value": 2.40, "unit": "%"},
    {"code": "gdp_growth", "name": "Real GDP Growth (YoY)", "value": 6.70, "unit": "%"},
    {"code": "usd_inr", "name": "USD/INR Reference Rate", "value": 84.50, "unit": "INR"},
]

# News sources with tier classification.
NEWS_SOURCES: list[dict] = [
    {"name": "NSE Corporate Announcements", "domain": "nseindia.com", "tier": 1, "is_primary": True},
    {"name": "BSE Corporate Filings", "domain": "bseindia.com", "tier": 1, "is_primary": True},
    {"name": "SEBI", "domain": "sebi.gov.in", "tier": 1, "is_primary": True},
    {"name": "RBI", "domain": "rbi.org.in", "tier": 1, "is_primary": True},
    {"name": "Press Information Bureau", "domain": "pib.gov.in", "tier": 1, "is_primary": True},
    {"name": "Financial Daily (demo)", "domain": "demo-financialdaily.example", "tier": 2, "is_primary": False},
    {"name": "Markets Wire (demo)", "domain": "demo-marketswire.example", "tier": 3, "is_primary": False},
]

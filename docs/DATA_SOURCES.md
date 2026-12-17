# Data Sources

This platform prefers **first-party and regulatory** sources. It ships in DEMO
mode with deterministic fixtures and makes **no external network calls** to any
source until a licensed adapter is explicitly configured.

> **Important:** The table below records our understanding of access and
> licensing. Terms change. **Before enabling any live adapter, re-verify the
> current terms of that source and obtain the required agreement.** We do not
> invent API endpoints: where a source has no documented supported API, the
> platform uses an **admin/manual import** path instead of pretending one exists.

## Source register

| Source | Data | Automated API? | Key/licence | Display/redistribution | Delay | Our integration |
|--------|------|----------------|-------------|------------------------|-------|-----------------|
| NSE (Data & Analytics) | Quotes, indices, F&O, corp announcements | Licensed feeds only; public site forbids scraping/bot access | Commercial licence | Restricted; redistribution needs licence | Real-time (licensed) / EOD | `MarketDataProvider` adapter (requires licence); DEMO fixture otherwise |
| BSE | Quotes, indices, filings | Licensed feeds; public site restricted | Commercial licence | Restricted | Real-time (licensed) / EOD | Same as NSE |
| SEBI | Orders, circulars, investor info | Public website; no general supported API | Public (attribute) | Generally permitted with attribution | N/A | **Admin/manual import** + link-out |
| RBI + Database on Indian Economy (DBIE) | Policy rates, macro series | DBIE provides downloadable data; no stable public REST API assumed | Public (attribute) | Generally permitted with attribution | Periodic | **Admin/manual import**; `MacroEconomicDataProvider` |
| Ministry of Corporate Affairs (MCA) | Company master data, filings | Paid/registered services | Paid | Restricted | N/A | Admin/manual import |
| Company investor-relations pages | Results, presentations | Varies per company | Usually public | Link-out; verify each | N/A | Link-out + admin import |
| Press Information Bureau (PIB) | Government press releases | Public website | Public (attribute) | Permitted with attribution | N/A | Admin/manual import |
| Ministry of Finance | Policy, budget | Public website | Public | Permitted with attribution | N/A | Link-out |
| Income Tax Department | Tax rules/utilities | Public website | Public | Reference only | N/A | Reference in FD tax notes |
| AMFI | Mutual-fund NAVs | Public daily NAV file | Public (attribute) | Permitted with attribution | EOD | Not enabled (MF module optional/future) |
| DICGC | Deposit-insurance rules (₹5,00,000 limit) | Public website | Public | Permitted with attribution | N/A | Referenced in FD module |
| Official bank websites | FD rates | Varies; scraping usually disallowed | Per-site terms | Per-site | Varies | **Admin/manual verified entry** with source URL + last-verified timestamp |
| IBJA | Bullion benchmark | Subscription/licensed | Paid licence | Restricted | Periodic | `GoldPriceProvider` adapter (requires licence); DEMO otherwise |
| MCX (via authorized vendor) | Commodity futures | Licensed vendor | Commercial licence | Restricted | Real-time (licensed) | Not enabled without licence |
| Broker APIs (Zerodha Kite, Upstox, Angel One, …) | Market data + execution | Yes, with **user's own** credentials | User holds account/app | Per broker terms; personal use | Real-time | `BrokerProvider` + `MarketDataProvider` adapters; **execution disabled by default** |

## Pre-adapter verification checklist

Before implementing/enabling an adapter, confirm and record:

1. Is API / automated access permitted (vs. scraping prohibited)?
2. Is an API key or commercial licence required?
3. Are display and redistribution permitted? Under what conditions?
4. Is attribution required? In what form?
5. Rate limits.
6. Data delay (real-time / delayed / EOD).
7. Retention restrictions.

Record the outcome here and in `docs/DATA_LICENSING.md` before shipping the
adapter. Until then the fixture (DEMO) provider is used and labelled as such.

## What DEMO mode does

- Uses deterministic, reproducible fixtures (seeded per symbol).
- Labels every datum `mode=DEMO`, `licence=fixture`, with `.invalid` demo URLs
  so no real citation is implied.
- Makes no outbound calls to any of the sources above.

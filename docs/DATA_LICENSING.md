# Data Licensing

This document states the licensing posture and the rules the platform enforces.

## Principles

1. **No scraping of prohibited sources.** We do not bypass bot protection,
   authentication, rate limits, paywalls or robots directives.
2. **No redistribution without a licence.** Exchange (NSE/BSE), bullion (IBJA)
   and commodity (MCX) data require commercial licences for display/redistribution.
   The platform ships adapters for these but keeps them **disabled** until a
   valid licence + credentials are configured.
3. **Attribution.** Public regulatory/government sources (SEBI, RBI, PIB, MoF,
   DICGC, AMFI) are shown with attribution and link-outs to the original.
4. **User-held broker credentials.** Broker market-data/execution uses the
   *user's own* account under the broker's terms. Credentials are never stored
   in source or browser storage and never logged.
5. **Honest labelling.** Demo/delayed/synthetic data is never labelled live.

## Licence classification (provenance `licence` field)

| Value | Meaning |
|-------|---------|
| `licensed` | Held commercial/exchange licence |
| `permitted_delayed` | Legally permitted delayed/EOD source |
| `public_domain` | Public regulatory/government data (attribute) |
| `fixture` | Deterministic demo/test data (not real) |
| `unknown` | Unclassified — treat as restricted |

## Configuration examples

Set these only if you hold the corresponding licence/credentials. Leaving them
blank keeps the app in DEMO mode.

```bash
# Licensed NSE market data
BMA_DATA_MODE=LIVE
BMA_NSE_API_BASE=https://<your-licensed-nse-endpoint>
BMA_NSE_API_KEY=<secret>

# Licensed BSE market data
BMA_BSE_API_BASE=https://<your-licensed-bse-endpoint>
BMA_BSE_API_KEY=<secret>

# Broker market data / execution (user-held)
BMA_BROKER_NAME=zerodha
BMA_BROKER_API_KEY=<user app key>
BMA_BROKER_API_SECRET=<user app secret>

# Licensed bullion benchmark (IBJA or authorized provider)
BMA_BULLION_API_BASE=https://<licensed-bullion-endpoint>
BMA_BULLION_API_KEY=<secret>

# Legal delayed/development data (if applicable)
BMA_NEWS_API_BASE=https://<licensed-news-endpoint>
BMA_NEWS_API_KEY=<secret>
```

## Retention

- Market quotes/bars: retain per the licence (many licences restrict historical
  retention/redistribution). Configure retention windows in the market calendar
  and ops policy before enabling live feeds.
- Personal data: see `docs/SECURITY.md` (export/deletion, retention config).

## Free/unofficial libraries

May be used **only** for local prototyping and must never be represented as
exchange-authorized production feeds. They are not wired into any default
provider.

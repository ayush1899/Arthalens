> December 2026 · [Application and model diagrams](docs/SYSTEM_GUIDE.md) · [Current results and restart checklist](docs/MONTH_END.md)

# ArthaLens implementation and verification

The research workflows run locally. Real-market acceptance and production deployment remain open. No order was submitted and no model was promoted.

## Earlier five-stock retraining and diagnosis

The full TejHQ window for all five selected names was replayed through December 18, 2026. See backend/data/private_tejhq/RESULTS.md and full_evaluation.json. The prior summary is preserved under prior_run. These files remain local. The verified [GitHub commit](https://github.com/ayush1899/Arthalens/commit/33a5353e88c495bac9c2fcce4b6e4466410777b5) on codex/tejhq-walk-forward contains code, tests, dependencies and documentation only.

The recurrent input window previously excluded the decision close. It now includes the current feature row, reserves a purged validation period for early stopping and uses a smaller network. RSI no longer replaces valid zero readings with neutral values. The temporal fusion model uses the entire training history. The close-direction ensemble uses shallower trees with stronger regularisation. Pooling across securities adds a separate forecast baseline which chooses regularisation on earlier data every 21 sessions.

| Measure | NSE | BSE |
|---|---:|---:|
| Close direction ensemble accuracy before | 48.64% | 51.67% |
| Close direction ensemble accuracy after | 49.42% | 56.67% |
| Base-rate accuracy | 48.11% | 51.94% |
| New ensemble Brier score | 0.25116 | 0.24765 |
| Base-rate Brier score | 0.25093 | 0.25056 |
| Retrained always-invested XGBoost ranker | −94.07% | −22.73% |
| Pooled daily forecast with cost filter | −3.43% | −0.20% |
| 21-session strategy | +5.93% | 0.00% |
| 21-session equal-weight comparison | +7.89% | +5.38% |

The daily filter kept only 23 of 1,187 NSE trades and 2 of 107 BSE trades. Most of the loss reduction comes from lower exposure. The longer holding period introduces overnight risk. It had a 38.92% NSE drawdown and stayed in cash on BSE. BSE recurrent accuracy declined. These revisions reused previously inspected evaluation periods, so improvements need fresh forward data. No strategy qualified for deployment.

## Personal TejHQ research

The [TejHQ data terms](https://tejhq.dev/data-terms) dated 2026-11-26 explicitly include personal model training and private storage. This corrects the earlier conclusion drawn from the dataset card alone. This run is for one individual's private research. TejHQ says commercial use includes work inside a business or for other people and requires its Pro plan. It does not grant exchange rights or allow republication of the raw dataset. Before any business use, resolve exchange requirements, verify the current TejHQ plan and obtain clarification for reuse of research artifacts. No commercial permission has been recorded. The private runner writes to the ignored backend/data/private_tejhq directory and has no application endpoint, scheduled job or promotion path. Keep that directory out of all deployments.

For the five symbols used in the earlier checks, the keyless OHLCV and corporate action endpoints supplied the full available time span through the trading date returned by the status API on this run. The total was 24,090 stock-session records.

| Venue | First date | Last date | Observations per stock | Stocks |
|---|---|---|---:|---|
| NSE | 2010-01-04 | 2026-12-18 | 4,209 | INFY, ITC, TCS, RELIANCE, HDFCBANK |
| BSE | 2024-07-08 | 2026-12-18 | 609 | Same five |

The historical Infosys ticker INFOSYSTCH supplied 374 early observations, ending June 28, 2011. INFY starts the next day. Checks include exact exchange and symbol, OHLCV ordering, positive volume, matching trading calendars, date boundaries, source digests, split and bonus adjustments from the ex-date and a check for unexplained overnight changes above 25%. This is a fixed survivor sample with revised history. It excludes reinvested dividends and does not reconstruct all demergers or historical vintages.

From backend on this workstation, run the private workflow with the following PowerShell commands. Add --offline to reuse the existing inputs. The provider's date and terms may change. Recheck the terms before another download.

~~~powershell
$env:OMP_NUM_THREADS = "2"
$env:PYTHONPATH = ".pytest_cache/chronos/overlay;.pytest_cache/chronos/lib;.pytest_cache/plugins"
$env:HF_HUB_OFFLINE = "1"
$env:BMA_CHRONOS2_PATH = (Resolve-Path ".pytest_cache/chronos/weights").Path
python -m scripts.private_tejhq --personal-only
~~~

The private output includes RESULTS.md, full_evaluation.json, raw/manifest.json and personal_models. The 70/30 classifier tests next-session close above open. The 80/20 tree ensemble tests next close above current close. Both withhold a boundary label and warm up for 252 observations. The five expanding windows reuse the latter holdout. The ranking simulation invests in one stock at each open and exits at the close. In the original run at 20 basis points round trip, simulated cumulative returns were −96.73% on NSE over 1,187 sessions and −19.41% on BSE over 107. Both rankers failed the performance criteria.

The general app.ml.exchange_research CLI still checks separately reviewed permissions for broader use. No application entitlements were relaxed. The personal workflow is isolated from commercial and production services.

## Credential-free model training

Forecast Lab → Research desk → Open data results reads the authenticated /api/intelligence/open-research endpoint. Models predict whether the next published observation in the series is strictly higher. These are historical comparisons using the retrieved vintage. They do not reconstruct publication dates or earlier revisions. The Indian share-price series is a monthly national index. The currency series records rupees per US dollar. Neither contains individual stock bars, so the daily equity ranker, intraday strategy and paper account remain isolated.

| Source | Observed range | Records | Training / test | Ensemble accuracy | Training base-rate accuracy | Ensemble / baseline Brier |
|---|---|---:|---:|---:|---:|---:|
| OECD India share prices | 1957-01 through 2026-11 | 839 | 650 / 163 | 66.26% | 63.19% | 0.2273 / 0.2382 |
| Federal Reserve USD/INR | 2000-01-03 through 2026-12-11 | 6,754 | 5,382 / 1,346 | 49.11% | 50.15% | 0.2527 / 0.2514 |

OECD (2026), [Financial market, monthly share prices, India, 2015 = 100](https://sdmx.oecd.org/public/rest/v1/data/OECD.SDD.STES,DSD_STES@DF_FINMARK,4.0/IND.M.SHARE.IX.....?format=csvfilewithlabels), OECD Data Explorer, accessed 2026-12-20. The [OECD data terms](https://www.oecd.org/en/about/terms-conditions.html) permit adaptation with attribution subject to any additional rights. No additional restriction was indicated in the retrieved series metadata. Retain OECD acknowledgement and the same downstream attribution requirement when sharing derived work. Federal Reserve Board, [H.10 historical exchange rates](https://www.federalreserve.gov/releases/h10/hist/dat00_in.htm), accessed 2026-12-20, under the [Board public-domain policy](https://www.federalreserve.gov/disclaimer.htm). Calculations are project estimates. No source endorsement is implied.

The first 24 observations supply lagged features. A one-observation gap separates the training labels and test origins. The final observation supplies only a target. The binary ensemble averages XGBoost, LightGBM and CatBoost probabilities. Predictions from all six saved models were reproduced from the source files. In five expanding windows over the same test regions XGBoost improved Brier score in four windows for shares and two for currency. Lower is better. These are overlapping evaluations, not independent evidence of profit.

GRU, LSTM, compact TFT, HMM, dynamic blending, quantile forecasts, Isolation Forest and pretrained Chronos-2 were evaluated on both histories. The recurrent classifiers use a separate three-class target. Chronos-2 uses the last 12 origins and can have pretraining overlap. ARIMA and GARCH were fitted in each expanding window. No trading decisions or automatic model promotions use this work.

Run the following from backend on this workstation. Fresh environments need the base, temporal and requirements-open.txt dependencies and local Chronos weights for all benchmarks.

~~~powershell
python -m scripts.research_runtime --train-open
~~~

The command fetches both fixed sources and publishes the audited report after replay. Local files under backend/data/open_research include source bytes by SHA-256, retrieval receipts, saved tree models, held-out arrays, and audited.json. This directory is ignored by Git. No raw exchange data from informational lookups is accepted. No credential-free 25-year individual NSE/BSE price dataset was verified for model training.

## Verification

- The final backend suite passed 376 tests in 205.63 seconds with CatBoost installed. Four separate live checks passed for authenticated NSE equity pagination, India VIX, MFapi and both Dhan masters. Run python -m pytest tests/live_reference_checks.py from backend to repeat these external calls. A separate four-test run with TEST_FLAME2=1 used the installed Hindi weights through the authenticated endpoint. The focused daily report, market integrity and intelligence run passed 16 tests including the new importer. The tracking profile separately passed three ranking tests with Optuna and MLflow enabled.
- Frontend lint, TypeScript, Vite build, 7 unit tests and 5 Chrome scenarios passed. Browser coverage includes private upload and retrieval and the ranking view. The charts bundle still exceeds the 900 kB warning threshold.
- The combined runtime loaded the API, Chronos, Optuna, MLflow, RapidOCR and Upstox SDK. A local Chronos-2 checkpoint ran inference on demo data. All eight research entries ran on a 48-row holdout. These checks establish execution only.
- A disposable SQLite migration reached head. PostgreSQL migration SQL and hybrid vector lookup ran in embedded PostgreSQL with pgvector. Docker Compose configuration passed. Docker Desktop failed to start, so native container startup, shared-volume recovery and a production database upgrade remain unverified. No existing application database was migrated. The disconnected old 002 revision is archived in backend/alembic/legacy. Review any database stamped with that revision before migration.
- BGE-M3 produced 1,024-dimensional vectors. Local Ollama selected a matching quotation. FinBERT classified an English sample. OCR recovered the number 12345 from a scanned test PDF but inserted an extra letter in the heading. Verify extracted text against original documents.

## Implementation by phase

| Phase | Integrated workflows | Limits |
|---|---|---|
| Data | Read-only Upstox OAuth, keyring, instrument sync, V3 stream decoding, daily and intraday acquisition, NSE/BSE local reports, staging, reconciliation, Parquet exports, publication-aware events and macro adapters. | The [Upstox master](https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz) supplied 2,966 mappings and 2,827 distinct equity identities. The [World Bank](https://api.worldbank.org/v2/country/IND/indicator/NY.GDP.MKTP.KD.ZG?format=json) supplied 50 GDP observations. These are current vintages. |
| ML | Purged ensembles, probability calibration, cross-sectional XGBoost ranking, Optuna, MLflow, holdout rank correlation, bootstrap comparison and independent cash replay. Ranking uses aligned sessions and forward adjustments for published splits and bonuses. | The selected equity universe can have survivorship bias. Raw closes exclude dividend reinvestment. Default ranking costs are illustrative at 20 bps round trip. The directional forecast service still fits on request. |
| Financial research | Forecast Lab supports authenticated private filing upload, PDF and OCR, HTML, CSV, XML and XBRL context extraction, hybrid search, citation selection, abstention and local sentiment. | User and mode filters apply. A matched quotation cannot verify every inference. FLAME2 Hindi is installed and tested. BMA_INDIC_SENTIMENT_PATH can override it with a compatible classifier. Multilingual news ingestion and real filing accuracy have not been validated. |
| Institutional research | Options by expiry, futures basis and positioning, later expiry OI share, ownership and delivery changes, institutional flows, India VIX and sector performance relative to NIFTY 50. | Positioning is inferred. Sector comparison requires 21 aligned closes. Live chains and historical derivatives coverage remain unverified. |
| Forecast research | GRU, LSTM, compact TFT, filtered HMM, dynamic ensembles, conformal intervals, quantile forecasts, Isolation Forest, GARCH, ARIMA and [Chronos-2](https://huggingface.co/amazon/chronos-2). | Research benchmarks use separate evaluation paths. No evidence of live forecasting advantage or production interval coverage. |
| Operations | Session-based outcomes, interval tracking, shadow scores, drift detection, durable ranking jobs, lease recovery, retraining, independent promotion review, rollback history and paper account replay. | Single-host SQLite job registry. Celery or the local scheduler can run maintenance. Deployment requires explicit review. Rollback tests use a simulated eligible candidate. No live failover rehearsal. |

## Additional historical sources and Hindi sentiment

In Forecast Lab open Research desk, then Public history. The authenticated /api/intelligence/reference endpoint uses on-demand external requests. Its responses are marked private and no-store. Stock prices are raw and include a separate corporate action lookup. The date selector limits observed periods, without reconstructing historical publication vintages. The reference paths have no training or staging hooks.

- [NSE Bhavcopy MCP](https://www.nseindia.com/nse-mcp) returned 61 RELIANCE observations from 2026-09-21 through 2026-12-18 and 244 India VIX observations from 2025-12-22 through 2026-12-18. Use Earlier observations for pagination. NSE restricts this access to noncommercial informational use and grants no training rights. The 2002 RELIANCE probe returned no history.
- [MFapi](https://www.mfapi.in/docs/) returned 3,230 NAV observations for scheme 125497 from 2013-11-18 through 2026-12-18. These are fund net asset values.
- [DhanHQ](https://dhanhq.co/docs/v2/historical-data/) supplies a separate read-only daily equity import. Both live instrument masters matched RELIANCE to INE002A01018. The historical endpoint requires DHAN_ACCESS_TOKEN with market data access. Staging tests used simulated responses. The importer reads completed days, requests annual windows, validates date boundaries and checks NSE ISIN against an available Upstox mapping. Only use time ranges for which security identity and data rights are established. Do not assume complete data before listing.
- [FLAME2 Hindi](https://huggingface.co/Kenpache/flame2-hindi) is an Apache-2.0 Hindi financial headline classifier. The installer pins revision 978e04066859da8b9be884d634acf3bfc361a1da and checks the SHA-256 of the weights. The installed local model classified three original headlines as positive, negative and neutral as expected. The authenticated API also passed a real-weight inference test. This is a smoke test. Devanagari is assumed to be Hindi and other Indic scripts in the supported detection range abstain by default. Scores are uncalibrated. Use Private filings to analyse a headline locally. No text goes to a hosted model.

From backend, the following commands verify identities without credentials. The final command needs a private Dhan token and the appropriate subscription. Configure reviewed entitlements before importing training data.

~~~powershell
python -m app.providers.dhan_history NSE RELIANCE --check
python -m app.providers.dhan_history BSE RELIANCE --check
$env:BMA_DATA_MODE = "DELAYED"
python -m app.providers.dhan_history NSE RELIANCE --start 2001-12-20
~~~

The Hindi weights are already installed locally under backend/data/models. For a fresh checkout run python -m scripts.install_hindi from backend and install requirements-hindi.txt into a compatible Python environment. The Windows batch launcher requests those dependencies when it finds the weights. The batch launcher's fresh virtual environment was not exercised. Use the verified local research runtime below on this workstation.

## External dependencies

Upstox login requires a broker application and consent. FRED requires FRED_API_KEY. Official NSE archive requests timed out and BSE returned HTTP 406. The public quote probe returned no usable equity history. The 25-year daily and 2022 onward intraday targets remain unverified. Backfill, historical constituents and delistings, institutional and ownership series, corporate actions, RBI and MOSPI releases and real-data validation need authorised source files or reachable feeds. Do not infer complete coverage from a successful import.

Set BMA_DATA_ENTITLEMENTS to a private JSON file containing an array of reviewed grants before staging training data. Each grant needs agreement_ref, provider, symbols, history_start, history_end, expires and model_training. Use ISO dates, uppercase symbols and the provider name upstox-market-data, NSE-local-csv, BSE-local-csv, dhan-historical-NSE or dhan-historical-BSE. Set model_training to true only for a documented grant. A reference cannot establish rights on its own. Existing observations with unknown provenance remain blocked. Rankings require consistent NSE identity and provider, valid permissions and no unresolved quarantine.

## Local research launcher

Build frontend with npm.cmd run build from frontend. From backend run the commands below in separate sessions as needed.

~~~powershell
python -m scripts.research_runtime --check
python -m scripts.research_runtime
python -m scripts.research_runtime --api
~~~

The default launches a temporary demo at http://127.0.0.1:18743/login. The API option uses the configured environment and database on loopback port 8014. The runner discovers packages and weights under backend/.pytest_cache on this workstation. Clearing that cache removes optional installations. It selects local BGE-M3 when installed in Ollama. This machine used llama3.2:3b with 4 GB VRAM. For permitted research only, add --noncommercial-finbert after checking the [FinBERT licence](https://huggingface.co/ProsusAI/finbert). For fresh installations consult [temporal setup](docs/TEMPORAL.md), [broker setup](docs/UPSTOX.md) and the optional backend requirements files. Keep incompatible Transformers major versions in separate environments.

## Additional ingestion and operations

See the [ledger guide](docs/INTELLIGENCE.md) for identities, dated membership, participant files and event schema. Supply actual publication timestamps where known. The local index reader expects Index Name, Index Date in DD-MM-YYYY format and Closing Index Value. Domestic macro imports require source, metric, value, unit, effective and published columns.

~~~powershell
$env:BMA_DATA_MODE = "DELAYED"
python -m app.services.intelligence master
python -m app.services.intelligence indices ./indices.csv
python -m app.services.intelligence coverage
python -m app.services.macro_feed RBI ./rbi.csv
python -m app.services.macro_feed MOSPI ./mospi.csv
python -m app.services.macro_feed FRED DGS10 --unit percent
~~~

Forecast Lab uses /api/intelligence/snapshot, /api/research-docs and /api/rankings. Analysts can submit jobs and administrators can review eligible candidates. Use /api/paper/reconciliation to inspect paper account discrepancies. Keep the scheduler running for queued work. In non-demo mode configure BMA_REPORT_SYMBOLS or import the current NIFTY 50 membership and instrument master for the default daily report.

## Storage and verification boundaries

Run backend commands from backend. Daily staging writes data/market_history/<mode>/staging.sqlite. BSE uses a separate bse subdirectory. Existing JSONL files are preserved and excluded. The bars key is symbol and date within each exchange and mode. Conflicting revisions go to quarantine. Coverage counts staged observations and does not certify completeness or resolve historical symbol reuse. Exports create unique year-partitioned snapshots. Intraday files live in data/intraday/upstox grouped by instrument and interval. Resume with identical arguments. Different ranges may overlap. No production PostgreSQL migration was applied.

Local reports require DELAYED mode. CSV input supports selected UDiFF cash columns, historical NSE EQ and historical BSE equity columns. Supply the date for legacy BSE. Verify the exchange, date and permissions before importing. The digest identifies input bytes and cannot prove origin. Unadjusted source closes are also stored in the legacy adjusted-close field. Do not use that field for total returns. Local staging and research exports are separate from the forecast provider. No automated promotion from staging into training exists.

The registry only selects fixture providers in DEMO. Missing commercial feeds can return 503. This protection does not certify every legacy direct fixture import or persisted record. The model-card command rejects unknown licences, which includes the current default historical providers. Backtest results carry provenance. Demo metrics are test data only.

## Local verification commands

The Windows verification used Python 3.14.6 with existing packages and additional packages installed into the local test cache. It did not validate a fresh installation of every legacy requirements pin. The existing Python environment included torch 2.13.0, XGBoost 3.4.1 and LightGBM 4.7.0. Docker Desktop's Linux engine was unavailable. The host pip check found botocore 1.34.144 requires python-dateutil below 3, while the shared environment has 4.0.0. No global package was changed.

From the repository root in PowerShell, use the existing local environment for the backend suite.

~~~powershell
Set-Location backend
$env:PYTHONPATH = ".pytest_cache/plugins;.pytest_cache/upstox"
$env:OMP_NUM_THREADS = "2"
python -m pytest -q -o addopts=""
Set-Location ../frontend
npm.cmd ci --ignore-scripts --no-audit --no-fund
npm.cmd run lint
npm.cmd test
npm.cmd run build
$env:LOCAL_SMOKE = "1"
$env:PLAYWRIGHT_CHANNEL = "chrome"
npm.cmd run e2e -- --workers=1
Set-Location ..
~~~

If the local test cache is empty, recreate the core test plugins in the same existing Python environment with the following command from backend.

~~~powershell
python -m pip install --target .pytest_cache/plugins --no-deps pytest-asyncio==1.5.0 statsmodels==0.15.0 arch==9.0.0 patsy==1.0.3 duckdb==2.0.1
~~~

After building the frontend, start a disposable demo from backend with the following command. Open http://127.0.0.1:18743/login and use the documented demo account. Stop with Ctrl+C. The demo database is temporary. The smoke runner is for loopback testing only.

~~~powershell
python -m scripts.demo_smoke
~~~

## Data workflows

Use a separate PowerShell session in backend with the test cache on PYTHONPATH if the analytics packages are absent from the main environment. The following are examples for authorised data. Replace filenames with the actual local files. No example files are bundled.

~~~powershell
$env:BMA_DATA_MODE = "DELAYED"
python -m app.services.exchange_reports NSE ./nse.csv
python -m app.services.exchange_reports BSE ./bse.csv --date 2024-01-01
python -m app.services.market_data_pipeline coverage RELIANCE
python -m app.services.market_data_pipeline export --exchange BSE
~~~

For Upstox, set BMA_BROKER_NAME to upstox, BMA_BROKER_ACCESS_TOKEN to an authorised token via private configuration, and BMA_BROKER_INSTRUMENT_KEY to a JSON file mapping uppercase symbols to broker instrument keys. Restart after changing credentials. Confirm the connected provider before acquisition. The following examples request a daily snapshot and one month of five-minute bars. Training also requires the reviewed permissions described above.

~~~powershell
$env:BMA_DATA_MODE = "LIVE"
python -m app.services.market_data_pipeline capture RELIANCE
python -m app.services.market_data_pipeline coverage RELIANCE
python -m app.services.market_data_pipeline export
python -m app.services.intraday RELIANCE 5m 2024-01-01 2024-01-31
python -m app.ml.run_backtest RELIANCE 5d 42
python -m app.ml.train RELIANCE
~~~

Keep the training guard in place until a verified provider conveys the correct licence and validation metadata. Never relabel unknown observations to pass it.

## API and UI

Authenticated requests include GET /api/forecast/history-coverage?symbol=RELIANCE, GET /api/forecast/options/RELIANCE?expiry=YYYY-MM-DD and GET /api/forecast/research-status. Forecast Lab shows staged NSE coverage separately from model inputs. Open the Upstox accordion and select an expiry to request a chain. The retrieval timestamp records receipt. Exchange freshness remains unknown.

Provider references include [Upstox historical data](https://upstox.com/developer/api-documentation/v3/get-historical-candle-data/), [quotes](https://upstox.com/developer/api-documentation/get-full-market-quote/) and [options](https://upstox.com/developer/api-documentation/get-pc-option-chain/).

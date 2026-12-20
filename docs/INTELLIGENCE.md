# Research intelligence ledger

Run from backend in PowerShell. Only authorised files belong in DELAYED mode. The command-line importer trusts the supplied provenance, security mapping and publication dates. It cannot verify the rights or authenticity of a local file. Published split and bonus events can adjust authorised ranking histories. Other observations support research snapshots.

~~~powershell
$env:BMA_DATA_MODE = "DELAYED"
python -m app.services.intelligence macro
python -m app.services.intelligence nifty
python -m app.services.intelligence participants ./participant.csv --date 2025-03-03 --timestamp 2025-03-03T19:00:00+05:30
python -m app.services.intelligence import ./events.jsonl
python -m app.services.intelligence snapshot --symbol RELIANCE --timestamp 2025-03-04T10:00:00+05:30
python -m app.services.intelligence coverage
~~~

The macro command captures the latest World Bank Indian annual GDP growth vintage. Its first observation time in this system determines availability. Earlier forecasts cannot use today's revised values. The NIFTY 50 command accepts a local complete constituent CSV as an optional argument. Import complete historical files in chronological order with the observed publication timestamp. A new list closes membership for missing constituents without marking them delisted. The participant CSV reader derives aggregate futures open interest from NSE participant reports. Timestamps default to receipt for local CSV files. Coverage counts all stored revisions.

For local JSONL, use one Event per line. Inspect the schema with the following command.

~~~powershell
python -c "from app.services.intelligence import Event; print(Event.model_json_schema())"
~~~

- Use the same security_id across name changes and corporate events. NIFTY imports use NSE followed by a colon and ISIN. Supply your own stable mappings when ISIN changes. Security events use metric NSE or BSE, symbol, optional sector and isin, and value 1 for active or 0 for inactive. Unresolved or ambiguous symbols return only market data.
- Use effective for economic date and published for actual timezone-aware public availability. For revisions preserve metric, effective, expiry and security_id and advance published. Conflicting same-vintage values abort the batch. Each metric must use one consistent unit and scope. Include consolidated or standalone scope and quarter or fiscal year in financial metric names.
- Use MARKET for macro and aggregate institutional data. Never attribute aggregate purchases to a security. Use ownership and delivery percentages with unit %. Membership uses an index name and a 0 or 1 flag.
- Actions with metric split or bonus require the ratio of new total shares to old total shares. The snapshot reports their cumulative multiplier. Cash dividends and other actions remain separate. Prices are unchanged.
- Futures require expiry, spot, oi and closing price as value. Basis and changes come from matching contracts. Positioning labels are inferences. The later-expiry share is a descriptive concentration measure and can include contracts last observed on different dates.
- GET /api/intelligence/coverage and /api/intelligence/snapshot?symbol=RELIANCE use authenticated access. Supply as_of with an encoded timezone or UTC Z suffix. Times refer to declared publication and effective dates. The ingested field supports source auditing.

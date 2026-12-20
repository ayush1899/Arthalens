# Private stock research

This command is for a single individual's local, non-commercial use. Read the [TejHQ data terms](https://tejhq.dev/data-terms) before running. They cover the service and its added processing. Exchange terms apply independently. Do not publish the data or use this setup for clients or inside a business. Keep the entire backend/data/private_tejhq directory out of deployment contexts and shared backups.

From backend with the project dependencies installed, add requirements-private-research.txt in a compatible environment. Configure BMA_CHRONOS2_PATH to point to a local [Chronos-2 checkpoint](https://huggingface.co/amazon/chronos-2). The full comparison requires all optional models. No broker keys are needed.

~~~powershell
python -m scripts.private_tejhq --personal-only
~~~

Add --offline to reuse the last local manifest without fetching new prices. The raw files are checksum-verified on load. Outputs are overwritten on reruns. Keep a private copy of earlier reports before repeating an experiment. This command writes no production registry entries and sends no orders.

## Interpretation

The runner requests each venue's full available daily history for five fixed large-cap stocks. It joins Infosys's earlier symbol and applies bonus issues and splits forward on ex-dates. It stops for incomplete calendars or unexplained large jumps. This is a survivor sample with revised observations. Dividends, demergers, order-book liquidity, market impact and point-in-time membership are not fully modelled.

RESULTS.md and full_evaluation.json separate three questions.

- Can the models forecast next-session direction? Compare probability errors with the historical training base rate. The open-to-close and close-to-close targets have different chronological splits.
- Does the highest-ranked stock cover costs each day? The original simulation forces a trade. A separate walk-forward model pools securities, uses chronological inner validation to select regularisation and leaves capital in cash when expected return fails to exceed assumed costs.
- Does a longer horizon improve outcomes? The 21-session model uses next-open entries, up to one fifth of equity per stock, and half the round-trip fee per side on turnover. It exits at the final complete holding period. Compare it to equal weighting on the same dates and to uninvested cash.

The indicators use only data available through the decision close. The next opening fill is an assumption. The simulations use fractional units and a 20 basis point round-trip fee assumption. Results from periods already inspected during model development are retrospective. Reserve future sessions for independent evaluation.


## Testing on other issuers

From backend run the following for the expanded equity experiment. Use --offline after the first acquisition to reuse local data. The issuer groups are fixed in scripts/expanded_tejhq.py.

~~~powershell
python -m scripts.expanded_tejhq --personal-only
~~~

This requests daily OHLCV from the start of each venue's available TejHQ history to the latest reported trading date, plus split and bonus events. It uses a common calendar within each venue and lists exclusions. The 20-stock training set includes the original five. A second fit using only those five controls for the effect of adding stocks. Both use the same model specifications. The first evaluation reserves ten other issuers and a separate confirmation reserves twelve more. Neither group supplies training features, labels or scaling statistics. Each group uses cross-sectional features calculated from its own stocks at the decision close.

The last 756 NSE or 126 BSE decisions are held out. The final training label precedes the first decision. A regularised logistic classifier predicts next-close direction. A separate ridge regression predicts relative price returns over 21 sessions, from the next open to a later open. Half of capital is equal weighted and half is allocated to the highest-scoring half of stocks. The comparator holds equal weights on the same rebalancing dates. The simulated cost is 10 basis points on each side and includes liquidation. All returns exclude dividends. The portfolio results and direction accuracy measure different targets.

Each input manifest has a private directory under backend/data/private_tejhq/expanded with a RESULTS.md summary and audit.json containing date boundaries, sample counts, model parameters, prediction digests and sensitivity to fees. Compare the model digests across the two evaluations. Accuracy change intervals resample 21-session blocks jointly across stocks. Six blocks on BSE provide particularly limited evidence. Neither group is a prospective trial. Selecting surviving issuers and requiring complete histories can bias results.

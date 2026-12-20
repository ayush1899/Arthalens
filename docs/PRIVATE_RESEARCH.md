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

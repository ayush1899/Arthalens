> December 2026 · [Application and model diagrams](SYSTEM_GUIDE.md) · [Current results and restart checklist](MONTH_END.md)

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

## Cost-aware transfer audit

Run `python -m scripts.transfer_audit --personal-only` from backend. Use
`--offline` to replay the cached transfer_v2.json manifest. Keep all output
under data/private_tejhq/transfer_v2 local. The manifest digest identifies
the input snapshot. This experiment is isolated from trading and serving.

The two earlier evaluation cohorts are now development data. The 20-stock
control and expanded fit share a separate, fixed issuer holdout. The dates
overlap earlier work. Require complete matching sessions on each exchange,
which favors surviving issuers. Inspect exclusions before interpreting results.

Compare the next-close classifier separately from the 21-session relative
return model. The old allocation gives the top half a fixed tilt even when
forecasts nearly tie. The new allocation subtracts a round-trip cost hurdle
from each centered forecast magnitude, smoothly caps deviations at 30% of
each equal weight, and averages new and previous tilts. A separate chronological
training window of 4 to 36 blocks must beat equal weights at double fees
before any tilt is used. With less history or a failed comparison, selected_net
is passive. Report the cautious portfolio separately even when inactive.
This rule limits exposure to weak signals and cannot guarantee excess returns.

The local audit records gross and net performance, turnover, drawdown,
validation, prediction hashes and frozen parameters. All replays enter at
the next open, rebalance every 21 sessions and liquidate at the final open.
The base fee is 10 basis points per side. Returns exclude dividends and
additional tax and liquidity effects. Replaying this snapshot is replication,
not another independent test.

## Signal audit on additional issuers

Run `python -m scripts.signal_audit --personal-only` from backend. Use
`--offline` for the existing signals_v3.json snapshot. The output under
data/private_tejhq/signals_v3 includes a local report, validation results,
input digest, prediction digest, exclusions, coefficients and XGBoost models.
Do not publish these files or use them for live decisions.

The prior universe contains all issuers from the transfer audit. The next
36 symbols are fixed in the script. Alternating positions supply additional
training issuers and a separate test cohort. History and calendar checks can
reduce counts for each exchange. They condition the experiment on continued
availability, so results are subject to selection and survivorship bias.
Earlier studies used overlapping dates. Treat this as an issuer holdout,
not a prospective trial. Replaying the same inputs does not refresh it.

The prior row uses the previous feature design and prior training issuers.
Standard repeats that design with more issuers. Enhanced adds risk-scaled
price shocks, gap and intraday moves, momentum excluding the latest month,
relative ranks, volatility and volume interactions. Blend combines the two
linear classifiers with a shallow XGBoost classifier (25/25/50). Each
cross-sectional feature uses only contemporaneous members of its own panel.

Use the chronological validation period to minimize next-close Brier loss.
The independent 21-session portfolio comparison chooses the best return at
20 bps per side across equal weighting and two cost-aware ridge allocations.
The last validation liquidation precedes the first test decision. Retrain
on all resolved training labels before that decision, then freeze models
and choices. The prior active portfolio is a diagnostic control. The prior
study's selected passive strategy is represented by the equal-weight row.
All portfolios charge entry, rebalance and exit fees. Report cumulative
price returns at 10 bps per side alongside stressed returns. The paired
accuracy interval resamples whole 21-session blocks across all test issuers.
Intervals with few blocks should be interpreted cautiously.

## Separate earlier windows and prospective scoring

From backend, run `python -m scripts.context_audit --personal-only` or
append `--offline` to use temporal_v4.json. Keep the output local. The
snapshot directory name under data/private_tejhq/temporal_v4 is the input
manifest digest. A later fetch creates a new dated input snapshot.

All v3 issuers are now development candidates. The fixed FRESH list is
held out on both exchanges. Complete histories and aligned calendars are
required. This conditions eligibility on later availability. The last
historical exits precede the v3 first decisions. These are retrospective
dates that were previously used for development. Each estimator and its
selection step here use only training issuers and resolved earlier prices.
The previous candidate set is revalidated on its former training universe
for the same earlier windows. The short BSE window permits only three
21-session blocks and does not support a reliable profitability conclusion.

The new classifier blends stock and market interactions with the earlier
ensemble. The allocation candidate combines a regularized cross-sectional
rank regression with the earlier relative-return model. Validation selects
by Brier score and separately by returns at double transaction costs.
Equal weighting remains eligible. Results are cumulative price returns
after fees, excluding dividends, taxes and market impact beyond those fees.

A separate refit saves the next-session probabilities and next-open weights
to pending.json. To score without retraining, run
`python -m scripts.score_context --personal-only SNAPSHOT` with the
64-character directory name. This downloads updated prices for held issuers.
Append `--offline` to score against the current temporal_v4.json cache.
The command verifies the prediction digest and anchor closes. Direction is
scored after one session. Portfolio results need 22 subsequent opens for
a 21-session holding period including liquidation. Null outcomes mean
there is insufficient subsequent history. Keep the original snapshot.

## Pooled signal evaluation

From backend run `python -m scripts.pooled_audit --personal-only`. Add
`--offline` to replay pooled_v5.json. Keep data/private_tejhq/pooled_v5
private. Each input digest identifies a snapshot with coefficients, trees,
model choices, stress tests and a report. The experiment is isolated from
application forecasts, order routing and the previous pending snapshots.

The former context holdout joins training. Exclude all new test issuers
from each exchange's fit, validation, scaling and source models. Require
complete calendars. This favors surviving stocks and conditions eligibility
on later availability. The evaluation dates overlap earlier experiments.
The prior control repeats the earlier training universe and aggregate
selection procedure at the same cutoffs as the expanded fit.

Compare local models with a mix of risk-scaled moves and peer ranks.
On BSE, test an additional equal blend of local and older NSE forecasts.
The source uses only NSE development issuers and its final label must
precede the first BSE feature date. Never concatenate prices across venues.
Minimize validation Brier loss for next-close direction. For allocation,
replay each half independently at double fees. Require positive excess
in both halves and more than five basis points over equal weighting for
the entire stressed validation period. Otherwise retain equal weights.
This threshold is a research choice. It does not guarantee future returns.

The report includes diagnostic alternatives. Use the validation choices
for the main comparison. Returns are cumulative, exclude dividends and
apply 10 bps per side including liquidation. Only six BSE holding periods
are available. Whole 21-session blocks are resampled jointly across issuers
for the paired accuracy interval. Do not treat overlapping listings as
independent evidence or a replay as a new prospective test.

## Dated events and regime study

Run `python -m scripts.event_audit --personal-only` in backend with the
private research dependencies and DuckDB installed. Use `--offline` to
replay the events_v6.json and flows.parquet cache. Keep data and model
artifacts private. Results under events_v6 are research comparisons only.

Prices and actions come from TejHQ. Institutional data is adapted from
[tietiy, NSE FII/DII daily](https://huggingface.co/datasets/tietiy/nse-fii-dii-daily)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We pair
the provisional cash flows by date, scale net crore values using asinh,
and use the last earlier observation for up to four calendar days. These
are shared market signals. Gaps are masked. No archival revision history
is available. Historical publication timing assumes the dataset's stated
after-close schedule. No claim of exchange redistribution rights is made.

scripts/research_filings.json is a small manually sourced seed. Each row
links its issuer result and, where present, the forecast source. Values
are consolidated INR crore. INFY uses profit attributable to owners, TCS
uses net profit and FORTIS uses profit after tax. Use the same reporting
basis for current and prior-year values. Add dated rows in the same schema.
A filing becomes available the day after publication and expires after 120
days. Quarterly profit margin and log revenue are separate from surprise
versus prior-year quarter profit. This seasonal baseline is distinct from
the optional analyst forecast surprise, which requires a pre-release date.
Only one analyst estimate is present in this snapshot. Missing indicators
distinguish absent observations from actual zeros. Consult train_coverage
and test_coverage in audit.json before interpreting any metric.

The regime features mark negative cross-sectional average 63-session
returns and average daily volatility over 2% at decision close. Each panel
uses its own same-session population. Both exchanges use the same final
126 decisions so dated flows are available before training ends. Compare
regularized classification and relative-return regressions under the same
cost-aware allocation. Portfolio returns are cumulative, exclude dividends,
and charge 10 bps per side. Six blocks of 21 sessions provide little
evidence for generalization. Earlier experiments used these market dates.

## Bank results and earnings previews

Run `python -m scripts.bank_audit --personal-only` from backend with the
existing event study's institutional flow cache. Use `--offline` to replay
banks_v7.json. Keep data/private_tejhq/banks_v7 private. No orders or
application predictions use these experiments.

The bank_results.json table contains manually matched quarterly figures
in INR crore. NII is net interest income. PAT is reported standalone
profit after tax. PAT divided by NII is a separate feature from nonbank
profit margins. Forecasts are dated sell-side estimates, generally from
one research firm, with polls where specified by the linked source.
They are not a uniform consensus. Original estimates in INR millions
are divided by 10 and billions multiplied by 100. Published precision
varies. Result and estimate links are attached to each observation.

For additional rows, verify the forecast was published before the actual
announcement and matches the same period, issuer, accounting basis and
units. The date available_after is a conservative data embargo through
the 15th of the second month after quarter end, not an announcement
timestamp. Require a longer embargo for later results. Missing estimates
remain unobserved. Features expire after 100 days and later reports
replace earlier observations. The surprise denominator has a 5% of NII
floor to bound the impact of small PAT estimates.

The former event holdout joins the training candidates. The previous
control uses the old universe and old inputs. The price-only and augmented
fits share expanded training stocks. Blend combines their probabilities
and relative scores 75/25 before cost-aware allocation. All models are
frozen before the first test decision. The test requires 380 matching
sessions including a 252-session feature warmup, with no backfilling.
Training still requires full histories. Both exchanges use the same
nine bank candidates and dates. Do not count dual listings as independent
trials. Quarterly values repeat over many stock-days. The paired 95%
interval resamples six 21-session blocks and has limited precision.

## Multisector holdout

From backend, after caching the bank audit inputs, run
`python -m scripts.sector_audit --personal-only`. Add `--offline` to require
the local bulk cache. The pinned [TejHQ archive](https://huggingface.co/datasets/tejhq/indian-markets)
supplies raw prices and split/bonus events for 18 new issuers. Keep the
private sector_v8 reports, prices and fitted parameters local. Recheck
permissions before any commercial use.

The linked March and June 2026 figures in scripts/sector_results.json
use INR crore. PL Capital's March-quarter PAT estimates on page 37 are
converted from millions. Wipro and Adani Ports use published averages.
Tata Consumer uses Kotak's estimate in the Informist table. Polycab has
no estimate here. Reported profit can differ from a broker's adjusted or
attributable basis. Treat the gap as a noisy signal. Colgate reports
standalone numbers. Delay March results through May 31 and June results
through August 15. Expire after 100 days. Sales and bank net interest
income occupy separate columns.

Compare blend and control on identical training universes. Both weight
price signals at 75% and the augmented model at 25%. Only blend includes
the additional nonbank inputs. Equal weight is rebalanced on the same
schedule. The next-close direction score differs from the open-to-open
portfolio objective. Returns exclude dividends and include liquidation.
The 84 decisions precede the October 30 archive cutoff. Training labels
end before the first decision. These dates overlap earlier studies and
complete-history selection can introduce survivorship bias. Both exchanges
share issuers. Four 21-session blocks give very limited uncertainty estimates.

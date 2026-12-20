# December 2026 handoff

Continue on **major-release-v1.0.0**. Read the [application guide](SYSTEM_GUIDE.md)
for the six diagrams. Historical phase reports describe earlier checkpoints.
Keep the incumbent unchanged. The risk experiment remains private and unpromoted.

## What lost money

In the prior 18-stock run the equal-weight baskets lost about 2.48% and 2.43%
before fees on NSE and BSE. The previous fully invested blend lost 2.39% and 2.26%
gross. Trading and liquidation reduced each return by another 0.21 percentage points.
The small relative tilts helped but did not offset market exposure. Counting correct
next-close directions ignores the magnitude of moves and uses a different horizon
from the 21-session portfolio.

The new training sets contain 129 NSE and 158 BSE instruments. The final training
label is June 29. Decisions begin June 30 with fills July 1 and liquidation October 30,
2026. Of 37 new issuer candidates, 35 qualified on NSE and 33 on BSE. The BSE sample
overlaps the NSE sample. These are previously withheld issuers on reused dates.
No prospective evidence is available. Complete calendar filters create selection bias.

| July to October 2026 | NSE | BSE |
|---|---:|---:|
| Prior blend accuracy | 55.374% | 52.165% |
| Candidate accuracy | 55.918% | 51.082% |
| Equal-weight net | −5.303% | −5.244% |
| Prior blend net | −5.304% | −5.261% |
| New earnings only, original mix | −5.304% | −5.265% |
| Candidate fully invested | −5.303% | −5.267% |
| Managed candidate | −5.699% | −6.226% |
| Equal weights with same cash rule | −5.701% | −6.223% |
| Candidate drawdown before cash rule | −13.492% | −13.651% |
| Drawdown with cash rule | −8.922% | −9.727% |

Returns are cumulative price returns with 10 basis points per side and final sale.
The benchmark is a rebalanced basket of the same stocks, not a published index.
The candidate gives equal weight to the price and augmented predictions. The prior
blend gives 75% to prices. Holding that mix fixed while adding the earnings rows
left both accuracy figures unchanged. The primary sample had no matched nonbank
estimates at inference. Eight NSE and ten BSE training quarters contributed to that
feature group. Do not attribute the NSE accuracy gain to the financials.

| Entry | NSE exposure | NSE basket gross | BSE exposure | BSE basket gross |
|---|---:|---:|---:|---:|
| July 1 | 63% | +1.51% | 63% | +1.63% |
| July 30 | 35% | +1.55% | 35% | +2.13% |
| August 28 | 87% | −7.94% | 93% | −8.07% |
| September 29 | 34% | +0.01% | 39% | −0.47% |

The rule reduced exposure during gains and raised it before the largest loss.
At matched exposure, stock selection changed cumulative performance by less
than one basis point on each venue. Four holding periods cannot establish an edge.

## Inputs and reproduction

The [earnings supplement](../backend/scripts/earnings_v9.json) links five dated
profit forecasts and their results in INR crore. Infosys already had a reported
quarter in the older filing channel. This adds its forecast and includes that
quarter in the sector channel. HCLTech contributes two periods. Marico and
Nestlé India contribute one each. Broker adjustments can differ from statutory
profit, particularly for one-offs. The [Tata Elxsi supplement](../backend/scripts/earnings_followup.json)
was obtained after reading the test result. It is an exploratory sensitivity check.
It added 69 covered stock-days on each exchange from a single result. Both
exchanges' saved parameters matched the original run exactly. Replay accuracy
was 55.918% on NSE and 51.046% on BSE. Managed returns were −5.700% and
−6.231%. This provides no evidence of a profitable improvement.

The backend suite recorded 405 passes and one skip. After the final reporting
changes, 11 focused checks passed. Ruff passed on changed Python files and
local links in the two new guides resolved. No browser or deployment test
was performed in this research pass.

Use the same local backend environment and existing bank manifest, flow snapshot
and pinned bulk cache described in [private research](PRIVATE_RESEARCH.md).
From backend on this workstation run each command separately.

~~~powershell
$env:OMP_NUM_THREADS = "2"
$env:PYTHONPATH = ".pytest_cache/plugins"
python -m scripts.sector_audit --personal-only --offline --risk
python -m scripts.sector_audit --personal-only --offline --followup
python -m pytest tests/test_exposure.py tests/test_sector_transfer.py tests/test_bank_transfer.py -q
~~~

The first run uses the original holdout. The second adds only the separate
test-issuer supplement. Compare the two sets of saved model files for equality.
Under backend/data/private_tejhq/risk_v9 each input digest has RESULTS.md,
audit.json and per-exchange parameters. Same-input reruns overwrite that directory.
Record the Git revision separately. The digest identifies inputs, not code.
Keep these files private. Review provider permissions before commercial use.

## Next month

1. Preserve the current code revision, issuer lists, dates and cost assumptions.
   Verify licenses, exchange calendars, corporate actions and newly released data.
2. Collect timestamped forecasts and matching reported profit on the same accounting
   basis for more issuers. Count unique releases before counting stock-days.
3. Reserve a later untouched period and assign dual listings to one issuer group.
   Compare with a constant-exposure baseline and the matched cash benchmark.
4. Select any exposure or model changes on earlier rolling folds only. Evaluate once
   after labels mature. Include turnover, dividend limitations, stress costs,
   drawdown, calibration and uncertainty across independent holding periods.
5. Keep paper trading separate. Require independent review before any promotion.
   No Docker work, production migration or live order is part of this checkpoint.

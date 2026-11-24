# MS5 increment of 2026-11-24: what the first incremental update changed (M5-04.6)

The first incremental update (M5-04) took the companies' SEC filings from 2026-10-30 to 2026-11-20 into a new processed run and a new
label run. This report compares the label run and the served predictions before and after it. Work log: `docs/worklog/longtimenos/1124.md`,
entries "M5-04 (continued)" and "Serving predictions for live claims (continued)". Evidence: `docs/evidence/m5/`.

| | Before | After |
|---|---|---|
| Processed run | `proc_20261122_r1` | `proc_20261123_r1` (+238 filings) |
| Label run | `labels_20261123_r2` | `labels_20261124_r1` |
| Predictions | A0's table of the freeze (`models/m401_A0_frozen_20261123_r1/`), M4-15's local table, no B2p table | `models/serving_20261124_r1/` |

## Claims

| Split (rows) | `labels_20261123_r2` | `labels_20261124_r1` |
|---|---|---|
| development | 183,505 | 183,505 (unchanged) |
| purged | 2,628 | 2,628 (unchanged) |
| live | 1,079 | 1,185 |
| held-out | 29,696 | 31,723 |

- **Newly resolved:** 104 live rows (claim mentions) left the live split because their outcome was reported. They are held-out rows
  now, so their verdicts are not counted here: held-out verdicts are read only by the final evaluation.
- **Newly open:** 210 live rows came from the new filings.
- The development rows did not change, so no model needs refitting (`docs/evidence/m5/labels_20261124_r1/check/check.md`).

## Predictions

The same frozen models scored the open claims before and after. A0 rows are claim mentions; family rows are claim mentions per family.

| Model | Before | After | In both | Changed | No longer open | New |
|---|---|---|---|---|---|---|
| A0, t0 value and probability: development rows | 4,391 | 4,391 | 4,391 | 0 | 0 | 0 |
| A0: live rows | 540 | 603 | 477 | 4 | 63 | 126 |
| Families (M4-15) | 1,138 | 1,250 | 1,029 | none above 6e-8 | 109 | 221 |
| B2p, dynamic probability | none | 603 | - | - | - | - |

- **A0, 4 changed rows:** three American Airlines mentions (p 0.855 -> 0.801) and one Acadia mention (0.776 -> 0.789). The new
  companyfacts snapshot holds the quarter that their t0 filings reported, so their XBRL history features changed
  (`docs/evidence/m5/proc_20261123_r1/checks.md`). No other live prediction changed.
- **Families by family** (after): revenue 606, capex 531, directional 65, gross margin 48; only capex is shown (ADR-0043 item 7).
  Both tables were computed on Linux. On this Mac the same code gives probabilities up to 0.021 apart, so the TabPFN steps run on Linux
  (`docs/runbooks/serving-predictions.md`).
- **B2p:** the first full table. 328 live revenue claims and 7,346 weekly snapshots, all scored, as of 2026-11-20. At their last
  snapshot, 244 claim mentions are served by the 90-day model, 317 by the 30-day model and 42 by the 7-day model. On 2026-11-23 only a
  15-claim smoke test existed.
- **Promoted model:** the M5-03 pointer `m503_ci_20261124_45340906930` is A0's configuration refitted by CI on `labels_20261123_r2`.
  Its probabilities equal the frozen A0's on every development and live row; its value quantiles differ by at most 4e-13 (relative).
  So the A0 rows above are also the promoted model's rescoring.

All runs left the held-out access log unchanged (0 -> 0).

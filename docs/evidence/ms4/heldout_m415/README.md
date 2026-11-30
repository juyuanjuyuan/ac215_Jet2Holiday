# Held-out result of M4-15's family bundle (protocol `m415_heldout_v1`, attempt 1)

Protocol: `docs/experiments/m415-heldout-protocol.md` (frozen 2026-11-30, code `4531994e`). Run once on 2026-11-30 (16:20-16:37
EST) on longtimenos' machine; `unified/run.json` holds the metrics, counts and hashes; ledger
`gs://claimledger/runs/heldout/m415_heldout_v1/unified/attempt_1.{start,result}.json`. Not investment advice; a miss is not an
accusation of bad faith.

Bundle `m415_bundle_20261124_r1` (unified TabPFN 3.5, one Platt map) at t0 against B0, the family's development base rate. Brier,
lower is better; model - B0 with a company-clustered 95% interval.

| Family | Claims | Companies | Share fulfilled | Brier model | Brier B0 | Model - B0 [95% interval] |
|---|---:|---:|---:|---:|---:|---|
| All four, pooled | 928 | 154 | 0.736 | 0.1467 | 0.1495 | -0.0028 [-0.0145, +0.0097] |
| Revenue | 585 | 96 | 0.875 | 0.1222 | 0.1153 | +0.0068 [-0.0061, +0.0198] |
| Gross margin | 71 | 19 | 0.789 | 0.1736 | 0.1755 | -0.0019 [-0.0522, +0.0554] |
| Capex | 216 | 95 | 0.333 | 0.2009 | 0.2258 | -0.0249 [-0.0454, -0.0059] |
| Directional | 56 | 35 | 0.768 | 0.1592 | 0.1793 | -0.0201 [-0.0418, +0.0030] |
| Non-GAAP, non-numeric | 0 | | | | | no held-out verdict (their readers ran on development only) |

Reading: only capex's interval lies below 0. On revenue the bundle is not better than the base rate (the interval contains 0). The
other intervals contain 0. No claim's outcome is after the cut-off (0 prospective rows in this label run).

`unified/predictions.parquet`: one row per scored claim (proposition_id, cik, family, t0_date, resolved_at, verdict, y, p_fulfilled,
p_raw, base_rate, fit, shown_in_api); `p_fulfilled` is the probability for M4-04's variant V5.

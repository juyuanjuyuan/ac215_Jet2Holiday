# MS5 prospective set: results (M5-05.2, M5-05.3)

Protocol: `docs/experiments/ms5-final-protocol.md` (frozen 2026-12-09, `src/eval/config/ms5_prospective.yaml` and
`ms5_prospective_families.yaml`, code commit `2f331ceb`). Every number below comes from the committed run records under
`docs/evidence/ms5/`. The quotable ones are rows of `docs/report/numbers.md` (ids in brackets); `python3 docs/report/build_numbers.py --check`
confirms that table. Brier: lower is better. Intervals: company-clustered bootstrap, 1,000 draws, seed 20261104, 95%. A cell with fewer than
30 scored claims shows counts only. Not investment advice; a guidance miss is not an accusation of bad faith.

## 1. The set
- **Definition:** held-out claims (issued from 2025-01-01) whose outcome was first reported after the M4-02 cut-off (2026-10-29) and by
  2026-12-07, in the cut-off label run `labels_20261207_r1` (the weekly run of 2026-12-07). The M4-02 rows are not re-evaluated.
- **Manifest** (`prospective/manifest/`, M5-04.7): 122 rows, 32 companies `[P1]`: revenue 78, capex 36, gross margin 8; 74 rows in
  scope for the revenue candidates. Issue year 2025: 18, 2026: 104. `window_ids_sha256` `19076346...`.
- **Same set check:** the run records of A0, B2, the analyst benchmark and the family bundle all hold the manifest's `window_ids_sha256`.
- **One attempt per candidate,** all on 2026-12-09 (17:29 to 18:29 UTC), all `status: ok`; no rerun. The ledger in
  `gs://claimledger/runs/heldout/` holds `attempt_1.start.json` and `attempt_1.result.json` for each of the five runs (protocol id
  `ms5_prospective_v1`: manifest, a0, b2, analyst; `ms5_prospective_families_v1`: unified). The local held-out access log has one line per
  run (5 lines). The log's `purpose` text says "M4-02 final evaluation" for these MS5 reads: the label is fixed in
  the frozen `heldout.py`, so it was left as it is.

## 2. A0 (frozen quantile LightGBM, revenue level and YoY) and the pooled view

44 claims from 27 companies, 42 fulfilled and 2 not `[P2]`. The pooled column adds them to M4-02's 561 claims; the two sets share no
claim (M4-02 outcomes end on 2026-10-29, the prospective ones start on 2026-10-30).

| A0 metric | Prospective (n = 44) | M4-02 (n = 561) | POOLED (n = 605) |
|---|---|---|---|
| MAE, percentage points | 2.18 [1.47, 3.19] | 3.02 [2.29, 3.88] | 2.96 [2.28, 3.79] |
| MAE minus guidance midpoint (B3) | -0.62 [-1.00, -0.25] `[P3]` | -0.34 [-0.58, -0.14] `[H3]` | -0.36 [-0.59, -0.17] `[Q2]` |
| MAE minus prior surprise (B4) | -0.93 [-1.44, -0.42] `[P4]` | -0.42 [-0.89, -0.09] `[H4]` | -0.46 [-0.89, -0.15] `[Q3]` |
| 80% interval coverage (target 0.80) | 0.91 [0.83, 0.98] `[P5]` | 0.78 [0.73, 0.84] `[H5]` | 0.79 [0.74, 0.85] `[Q4]` |
| 80% interval width, percentage points | 10.81 [8.64, 12.86] | 8.92 [7.75, 10.19] | 9.06 [7.96, 10.54] |
| Brier of P(fulfilled) at t0 | 0.096 [0.055, 0.148] | 0.132 [0.110, 0.156] `[H6]` | 0.130 [0.109, 0.151] |
| Base rate (B2) Brier | 0.068 [0.041, 0.116] | 0.113 [0.089, 0.143] `[H7]` | 0.110 [0.086, 0.136] |
| A0 Brier minus B2 (positive = A0 worse) | +0.028 [+0.001, +0.055] `[P6]` | +0.019 [-0.000, +0.037] `[H8]` | +0.020 [-0.000, +0.037] `[Q5]` |
| Pinball loss, 19 levels | 0.976 [0.710, 1.372] | 1.264 [0.934, 1.658] | not pooled |

- **Value:** A0's error is again lower than both rule baselines, by more than in M4-02.
- **Interval:** coverage 0.91 is above the 0.80 target; with 44 claims the interval still reaches 0.83. Pooled coverage stays at 0.79.
- **Probability at t0:** A0 is worse than the base rate, as in M4-02; here the interval excludes 0.
- **Breakdowns:** only issue year 2026 (38 claims; MAE minus B3 -0.57 [-0.96, -0.23]) and the 300 added companies, weighted (36 claims;
  -0.68 [-1.12, -0.17]) reach 30 claims. Level 25, YoY 19, issue year 2025 6, the original 50 companies 8: counts only.
- **LLM baseline:** none of the 557 pinned gpt-oss-120b responses belongs to a prospective claim `[P7]`, so it is not reported
  (protocol section 8, decision 2: no new LLM call).
- **Pooled:** `scripts/pool_heldout.py` reads only the two committed claims tables. Before pooling, it recomputes each part with the
  frozen scorer's functions and stops unless all 34 A0 numbers (rounded in the record) and 24 B2 numbers (unrounded, compared to a
  relative 1e-9) per part equal the run record (they did). Pinball loss is not pooled: the
  claims table keeps 3 of the 19 quantiles. Record: `docs/evidence/ms5/pooled/pooled.json`; test: `tests/eval/test_pool_heldout.py`.

## 3. Dynamic probability: B2p (served, TabPFN v2) and B2 (with consensus and price features) against B0

| Snapshot | n (prospective) | B0 Brier | B2 minus B0 | B2p minus B0 | B2p minus B0, M4-02 (n) | B2p minus B0, POOLED (n) |
|---|---|---|---|---|---|---|
| t0 | 44 | 0.068 | +0.008 [-0.014, +0.030] | +0.012 [-0.015, +0.038] `[P8]` | -0.010 [-0.022, +0.004] (559) `[H11]` | -0.008 [-0.020, +0.005] (603) `[Q6]` |
| 90 days | 39 | 0.071 | -0.022 [-0.035, -0.000] | -0.024 [-0.035, -0.003] `[P9]` | -0.058 [-0.087, -0.033] (433) `[H12]` | -0.055 [-0.081, -0.032] (472) `[Q7]` |
| 30 days | 44 | 0.068 | -0.018 [-0.035, +0.006] | -0.000 [-0.033, +0.049] `[P10]` | -0.048 [-0.068, -0.029] (554) `[H13]` | -0.044 [-0.064, -0.026] (598) `[Q8]` |
| 7 days | 44 | 0.068 | -0.022 [-0.037, -0.004] | -0.008 [-0.036, +0.041] `[P11]` | -0.046 [-0.068, -0.026] (554) `[H14]` | -0.043 [-0.063, -0.024] (598) `[Q9]` |

- B2p beats B0 at 90 days on the prospective set; at t0, 30 and 7 days there is no detectable difference. B2 beats B0 at 7 days and, by
  a hair, at 90 days.
- Pooled, B2p beats B0 at 90, 30 and 7 days and not at t0: the M4-02 pattern. The pooled numbers are dominated by M4-02's 554 claims.
- `[P10]` prints -0.000: the estimate rounds to 0 from below.

## 4. Analyst benchmark (ADR-0041)
No prospective claim has an I/B/E/S consensus at 30 days, so the headline comparison has n = 0 `[P12]`. The share of snapshots with a
consensus is 0.14 at t0 and 0 at 90, 30 and 7 days. Reason: the pull is M4-02's (protocol section 8, decision 1), and its statistics end
on 2026-08-20. B2 therefore runs without its consensus features on almost every snapshot. On claims without a consensus, at 90 days
(39 claims) B2 minus the base rate is -0.026 [-0.041, -0.007] and B2p minus the base rate is -0.027 [-0.042, -0.007]; at 30 days (44
claims) -0.019 [-0.038, +0.002] and -0.002 [-0.034, +0.044]. Only probabilities and Brier scores are written; no consensus or price
value is in the repository.

## 5. Family bundle (M4-15 unified TabPFN 3.5, all families)

| Cell | Prospective: n, model minus B0 | M4-15 held-out: n, model minus B0 |
|---|---|---|
| All families pooled | 68, -0.007 [-0.031, +0.012] `[P13]` | 928, -0.003 [-0.014, +0.010] `[F1]` |
| Revenue | 47, +0.027 [+0.006, +0.046] `[P19]` | 585, +0.007 [-0.006, +0.020] `[F2]` |
| Capex | 11, counts only `[P14]` | 216, -0.025 [-0.045, -0.006] `[F4]` |
| Gross margin | 6, counts only `[P16]` | 71, -0.002 [-0.052, +0.055] `[F3]` |
| Directional | 4, counts only `[P15]` | 56, -0.020 [-0.042, +0.003] `[F5]` |
| Non-GAAP, non-numeric | 0 `[P18]` `[P17]` | 0 |

- All families pooled: no detectable difference from B0, as in M4-15.
- Revenue: the bundle is worse than B0 on the prospective set (47 claims, 44 fulfilled; B0's Brier is 0.079).
- The family cells other than revenue are below 30 claims and show counts only.

## 6. What this changes
Nothing in the product: the display rule (ADR-0028, ADR-0043 item 7) stays. The prospective set is small (44 revenue claims, 2 misses),
so its intervals are wide. It agrees with M4-02 on the value forecast (A0 beats the rule baselines) and on the probability at t0 (no
better than the base rate). It is weaker than M4-02 for B2p at 30 and 7 days. The final report states these results in section 3.2.

## 7. Reproduce
Section 6 of the protocol (one command per candidate). Then
`PYTHONPATH=. uv run --project src/eval python scripts/pool_heldout.py --out docs/evidence/ms5/pooled/pooled.json` and
`python3 docs/report/build_numbers.py --check`.

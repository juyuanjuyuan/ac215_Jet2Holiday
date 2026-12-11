# Model card: dynamic probability B2p (`m4-11-b2p:m401_B2p_frozen_20261123_r1`)

Not investment advice. A missed guidance is not an accusation of bad faith.

Written for the final report (M5-05.6) from the frozen bundle's manifest (`docs/evidence/ms4/freeze_20261123/B2p/manifest.json`) and
the write-up `docs/experiments/m4-11-dynamic-probability.md` (sections M4-11.4 and "re-freeze on `labels_20261123_r2`").

## What it predicts
- For a company's numeric revenue guidance: the probability that it is met, recomputed as later filings arrive. It is evaluated at
  t0 (EDGAR acceptance time) and at 90, 30 and 7 days before the release that resolves the claim.
- The API serves it as `dynamic` on the live-claim screen, with its history, next to the development base rate.
- Method: TabPFN v2, one fit per point (`tpfnt_dyn_xg`), on the dynamic features plus the guidance block `xg`. Bundle files:
  `bundle.json`, `context.parquet`, `run.json` at `gs://claimledger/models/m401_B2p_frozen_20261123_r1/` (seed 20261104).

## Inputs (all public at the snapshot date)
- Dynamic features from the company's SEC filings and first-reported XBRL facts up to the snapshot date; the guidance block `xg` from
  SEC filings only (`src/predict/xguide.py`).
- **No licensed data:** no price, no FRED series, no analysts' consensus. B2p is the best of the ten declared candidates without
  licensed data (rule fixed on 2026-11-18 before any all-claims result was read).

## Data
- Label store `labels_20261123_r2` (withdrawn claims count as not fulfilled), processed run `proc_20261122_r1`, code `6bf10dbc`.
- Development: 4,056 revenue claims (96 withdrawn) and 120,898 snapshots, rolling folds with test years 2019-2024.
- The held-out set is read only through the frozen final evaluation (M4-02, MS5 prospective set).

## Development evaluation (rolling folds 2019-2024; B0 = the fold's base rate; company-clustered 95% intervals)

| Point | n | B0 Brier | B2p Brier | B2p - B0 | B2p ECE |
|---|---|---|---|---|---|
| t0 | 2,603 | 0.1697 | 0.1432 | -0.0264 [-0.0344, -0.0193] | 0.052 |
| 90 days | 2,029 | 0.1617 | 0.0822 | -0.0795 [-0.0942, -0.0654] | 0.026 |
| 30 days | 2,516 | 0.1526 | 0.0811 | -0.0714 [-0.0843, -0.0603] | 0.029 |
| 7 days | 2,518 | 0.1525 | 0.0804 | -0.0721 [-0.0859, -0.0612] | 0.027 |

## Held-out evaluation (ids in [`../numbers.md`](../numbers.md))
- M4-02 held-out test: at t0 no detectable difference from B0 `[H11]`; better than B0 at 90, 30 and 7 days `[H12]`-`[H14]`; not
  better than the consensus-only model at 30 days `[H15]`.
- MS5 prospective set (44 claims): better than B0 at 90 days `[P9]`; no detectable difference at t0, 30 and 7 days `[P8]` `[P10]`
  `[P11]`.

## Limitations
- Revenue claims only. Target periods use nominal month ends for every claim.
- Its family (TabPFN on these features) was scored on held-out claims once on the research branch before the M4-02 protocol
  (2026-11-06); this is disclosed in `docs/experiments/ms4-heldout.md` section 11.
- TabPFN on CPU gives different probabilities on macOS arm64 and Linux x86-64; the served tables were computed on Linux.
- The interval of a single probability is not served; the screen shows the base rate's interval and n next to it.

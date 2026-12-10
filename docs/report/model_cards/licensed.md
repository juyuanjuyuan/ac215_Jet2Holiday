# Model card: the two models on licensed data (consensus-only and B2)

Not investment advice. A missed guidance is not an accusation of bad faith.

Written for the final report (M5-05.6) from ADR-0041, `docs/experiments/analyst-benchmark.md` and
`docs/experiments/m4-11-dynamic-probability.md` (section M4-11.4). These two models read licensed data (I/B/E/S analysts' consensus,
CRSP prices). Their inputs and fitted files stay in the private bucket and on the machine that ran them. Only their probabilities and
Brier scores leave it: the API shows `analyst_probability` and `combined_probability`, never a consensus or price value.

| | consensus-only (`m4-11-consensus:m401_cons_frozen_20261123_r1`) | B2, combined (`m4-11-b2:m401_B2_frozen_20261123_r1`) |
|---|---|---|
| What it predicts | P(revenue guidance met) from the analysts' consensus alone; the benchmark ADR-0041 pre-registered | P(revenue guidance met) at t0 and 90, 30, 7 days before the release |
| Method | turns the consensus into a probability, fitted on the same folds and with the same calibration as our models (ADR-0041) | TabPFN v2 per point, `tpfnt_dyn_xg_px_cons`: B2p's features plus prices and the consensus; the best of ten declared candidates with any data (rule of 2026-11-18) |
| Licensed inputs | I/B/E/S | I/B/E/S, CRSP |
| Held-out result | B2p is not better than it at 30 days `[H15]` | not better than the consensus-only model at 30 days `[H16]` |
| Prospective set | no claim has a consensus at 30 days `[P12]` (the I/B/E/S pull ends on 2026-08-20) | same |

Ids refer to [`../numbers.md`](../numbers.md).

## Limitations
- The I/B/E/S pull ends on 2026-08-20, so claims after it have no recent consensus and the prospective comparison has no sample.
- B2's frozen file differs from its fold check by up to 1.9e-4 on 6 rows (cause not investigated; `m4-11-dynamic-probability.md`).

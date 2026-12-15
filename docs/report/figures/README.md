# Figures for the video and the blog (M5-05.8)

Drawn by `uv run --no-project --with matplotlib==3.10.7 python docs/report/figures/make_figures.py [figure ...]` (no name: all of them) from the committed run records
that `docs/report/numbers.md` reads; every number on a figure is in that table. Not investment advice; a guidance miss is not an
accusation of bad faith.

| File | Alt text | Numbers |
|---|---|---|
| `dynamic_vs_base_rate.png` | Dot-and-interval chart. On held-out claims, the served dynamic model's Brier score minus the base rate's is -0.010 at the claim date (interval reaches above 0, n = 559), -0.058 at 90 days before the release (n = 433), -0.048 at 30 days (n = 554) and -0.046 at 7 days (n = 554); the last three intervals lie below 0, so the model beats the base rate as the release nears. | H11-H14 |
| `reliability.png` | Two calibration plots on held-out claims. Left, the t0 model A0 (n = 561): every dot lies above the diagonal, so it under-states how often guidance is met. Right, the dynamic model 30 days before the release (n = 554): most claims sit in the two top bins, close to the diagonal. | H1, H13 (bins in the run records) |
| `coverage.png` | Dot-and-interval chart of the share of actual values inside A0's 80% range: 0.77 for held-out claims issued in 2025 (n = 449), 0.81 for those issued in 2026 (n = 112) and 0.91 on the prospective set (n = 44); the target line is 0.80 and every interval contains or exceeds it. | H5a, H5b, P5 |
| `dynamic_examples.png` | Line chart of the weekly probability that the FY2026 revenue guidance is met, January to December 2026, for two live claims whose guidance never changed, replayed by the served model from the filings public at each date. McCormick (net sales growth 13% to 17%, blue) jumps from 28% to 79% after its first-quarter report and reaches 84% after the second and 97% after the third. Pegasystems (revenue about $2.0 billion, orange) falls from 35% to 9% after its first-quarter report, rises to 13% after the second and falls to 3% after the third. | X1-X13 |
| `ladder.png` | Dot-and-interval chart of the share of development revenue claims met, by specificity tier: 73.1% for tier 1 (n = 186), 74.6% for tier 2 (n = 578) and 88.8% for tier 3 (n = 6,458); a line marks the reweighted (IPW) rate of 87.1%. | S4, S6-S8 |
| `../../evidence/ms4/m4-06_ledger_deployed.png` (example ledger, not copied) | Screenshot of the deployed company ledger (Apple): the track record per metric family and horizon next to the peer base rate, with n and a 95% interval, and the claims as chips coloured by verdict that open to their sentence. Taken for MS4 on an earlier label run: its numbers are not in `numbers.md`, so do not quote them; take a new screenshot from the GKE URL for the video. | - |

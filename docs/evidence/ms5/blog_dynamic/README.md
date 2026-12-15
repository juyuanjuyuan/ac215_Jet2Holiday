# Blog example: the weekly probability of two live claims (M5-07.4)

The blog shows how the served probability that a company meets its guidance moves when new results arrive. This folder holds the
data behind that figure (`docs/report/figures/dynamic_examples.png`) and why these two claims were chosen. Not investment advice; a
guidance miss is not an accusation of bad faith.

## What is captured

`api_capture.json`: the two claims as the deployed API served them on 2026-12-15 04:48 UTC (`GET /api/v1/claims/<id>` on
https://8-233-109-244.sslip.io, read in a browser; probabilities rounded to 4 decimals; the history length and the sum of its
probabilities were checked against the live API afterwards). API code `73165a3b`, contract 1.5.0, label run `labels_20261209_r1`,
dynamic model `m4-11-b2p:m401_B2p_frozen_20261123_r1`.

| Claim | Company | Guidance (FY2026) | Issued | Verdict now |
|---|---|---|---|---|
| `8d3c1b4fe24794c65672#1` | McCormick (MKC) | net sales growth 13% to 17% | 2026-01-22, 8-K `0000063754-26-000035` | `indeterminate` / `not_yet_reported` (open) |
| `7192f645d3fc12a5df88#1` | Pegasystems (PEGA) | revenue $2.0 billion | 2026-02-10, 8-K `0001013857-26-000015` | `indeterminate` / `not_yet_reported` (open) |

## Which series: `history`, not `published`

The figure plots `dynamic.history`: the served frozen B2p recomputes one point per week from the claim date, each from the filings
public at that date (point-in-time). These values were not shown on those dates: what earlier weekly runs actually served is `dynamic.published`,
which starts on 2026-11-20. Since the ADR-0051 amendment of 2026-12-15 (PR #327) the claim page charts both, the replay labelled as
such. Each weekly run recomputes `history`, and ADR-0051
measured that 99.3% of past points stay the same between runs while a few move (median 0.019, at most 0.26). So the figure is a
replay of the current model, and the blog says so. Both claims are live (issued after 2025-01-01, outcome not reported), so no
outcome of theirs can have been used to fit the model, which is fitted on development claims only (AGENTS.md section 5).

## How the claims were chosen (2026-12-14, with ewu18)

All 1,361 open claims of the deployed API were read (`GET /api/v1/claims?state=open`); 603 have a `history`. For each, the weekly
steps within one horizon were split into those within 7 days after a filing of the company (any claim of the company issued that day)
and the rest. Wanted: a step of at least 0.15 after a filing, no step above about 0.10 without one, and no later claim for the same
company, metric and period with different guidance before that step (the company never changed its guidance). A guidance change
makes the old claim's probability follow the new guidance, which a reader can see without a model, so those examples were left out.

| Claim | Step after a report | Largest step with no filing | Report |
|---|---|---|---|
| MKC | 0.283 -> 0.785 (week of 2026-04-02) | -0.100 (2026-03-05, after its quarter closed on 2026-02-28) | Q1, 2026-03-31: net sales +16.7%, outlook reaffirmed |
| MKC | 0.723 -> 0.838 (2026-06-25) | | Q2, 2026-06-25: net sales +16.7%, outlook reaffirmed |
| MKC | 0.748 -> 0.972 (2026-10-01) | | Q3, 2026-10-01: net sales +17.4%, outlook reaffirmed |
| PEGA | 0.346 -> 0.094 (2026-04-21) | -0.105 (2026-04-07, after its quarter closed on 2026-03-31) | Q1, 2026-04-21: revenue $430.0 million, down 10% on a year earlier; no revenue outlook given |
| PEGA | 0.066 -> 0.126 (2026-07-21) | | Q2, 2026-07-21: revenue $420.7 million, up 9% |
| PEGA | 0.149 -> 0.026 (2026-10-20) | | Q3, 2026-10-20: revenue $393.4 million; nine months $1.244 billion |

The report figures are from the companies' press releases (McCormick, 8-K of 2026-03-31 and its releases of 2026-06-25 and
2026-10-01; Pegasystems, its releases of 2026-04-21, 2026-07-21 and 2026-10-20). Other moves not caused by news: the first step after
the claim date (the claim-date model hands over to the 90-day model) and the switch to the 30-day model (MKC 2026-10-29, PEGA
2026-11-17). The small drops right after a quarter closes recur in other claims too; the blog figure says they happen.

Considered and not used (same scan): Terex (TEX) FY2026 sales $7.5-8.1 billion, 0.41 -> 0.82 after its Q1 report with the outlook
reaffirmed, then a raised range (a backup if only one rising claim is wanted, cut at 2026-07-29); MGP Ingredients (MGPI), drops of
about 0.16 with no filing; Illumina's "high-single-digit growth by 2027", which fell after a quarter in which the company raised its
guidance; LE, ANF and others whose moves follow a guidance change; PNC, whose steps follow its 10-Q weeks after the earnings release.

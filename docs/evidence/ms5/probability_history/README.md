# Claim page: probability over time (contract 1.5.0, ADR-0051), local run of 2026-12-08

Run by juyuanjuyuan's agent session (`docs/worklog/juyuanjuyuan/1208.md`, PR #281) on this machine. Nothing was deployed.

## How it was run
- Bundle: `LABEL_RUN=labels_20261207_r1 SERVING_RUN=serving_20261207_r1 SERVING_MANIFEST_SHA256=a3beda31... deploy/cloudrun/deploy.sh bundle`
  (read-only on GCS; held-out claims included, ADR-0025; no `EXPLANATIONS`). `PUBLISHED_RUNS=auto` picked the five earlier serving runs:
  `serving_20261124_r1`, `_r2`, `serving_20261126_r1`, `_r2`, `serving_20261130_r1`.
- `bundle.json` `published`: 1,759 points for 589 live claims (585 from `serving_20261124_r2`, 585 from `serving_20261126_r2`, 589 from
  `serving_20261130_r1`). Dropped: 72 because the claim is no longer live (resolved since, so held out), 15 dated on the claim's current
  `as_of`, and 1,170 replaced by the same day's rerun (`_r2`). No date was republished with a different value
  (`republished_value_moved` 0, `current_value_moved` 0). 14 of the 603 live claims have only the current point.
- API: `BUNDLE_DIR=out/api_bundle uv run --project src/api uvicorn src.api.main:app --port 9051`; frontend:
  `API_UPSTREAM=http://localhost:9051 npm --prefix src/frontend run dev -- --port 3051`.

## The cases
| Case | Claim | What the page shows | Screenshot |
|---|---|---|---|
| Open, several points | `97cdeb3be61033e86afe#1` (t0 2026-06-09) | The line through 70% (11-20, `serving_20261124_r2`), 71% (11-24, `serving_20261126_r2`), 72% (11-30, `serving_20261130_r1`) and 22% (12-04, served now). The issue date is marked. The caption says the first published value is from 2026-11-20. The hover readout and the table of the four values are shown. | `open_claim.jpg`, `open_claim_hover_and_table.jpg` |
| Open, phone width (375 px) | same | The same chart at its measured width. Text keeps its size. The first two dots touch; the table and the hover readout carry their values. | `open_claim_375px.jpg` |
| Open, one point | `0445acfb872ad4c843f1#1` (t0 2026-12-03) | "93%", as of 2026-12-04, 90-day model, as a plain value with no chart. | `open_claim_single_point.jpg` |
| Resolved | `b1c2e3140f42d84a0ca9#1` (development) | "No weekly probability was published for this claim: the dynamic probability covers open (live) claims only." Then "Issued 2024-09-11; resolved 2024-12-12, not fulfilled." | `resolved_claim.jpg` |
| Held out | `297669fa4d1a8c1e35b2#1` (t0 2026-09-03) | "Withheld: ..." with the issue and verdict dates, and no number. This claim was live and published on 2026-11-24 (`serving_20261124_r2`). It resolved on 2026-12-03, so the bundle dropped its points (`not_live_now`) and the API answers `published: []`. | `heldout_claim.jpg` |

Every case also shows "Not investment advice. A miss is not an accusation of bad faith." under the section.

The drop from 72% to 22% on `97cdeb3be61033e86afe#1` is the frozen B2p's own output in `serving_20261207_r1`. This work did not
examine why it dropped.

## Live on GKE, 2026-12-08 (PR #282)
Redeployed after #281 merged: code `36b84a3cc1b1`, bundle image `api-bundle:labels_20261207_r1-f8f3f47f67a7`, built with
`EXPLANATIONS` (sha256 `7ff1d66c...`, the LLM explanations the site already served). The rebuilt bundle has the same `published`
counts as the local run above (1,759 points, 589 claims, 5 runs). The live API gives the same answers as the local run:
`97cdeb3be61033e86afe#1` has three published points plus the current one; `0445acfb872ad4c843f1#1` has none plus the current one;
`b1c2e3140f42d84a0ca9#1` is `not_available`; `297669fa4d1a8c1e35b2#1` is `withheld` with `published: []`.

| Case | Screenshot (https://8-233-109-244.sslip.io, 800 px wide) |
|---|---|
| Open, several points | `live_open_claim.jpg` |
| Held out | `live_heldout_claim.jpg` |
| Resolved (development) | `live_resolved_claim.jpg` (the LLM explanation is still shown under it) |


## The replay added (2026-12-15, ADR-0051 amendment)

Local dev build of `ewu18/web-probability-history-replay` (`npx vite`, headless Chrome) against a mock API that serves McCormick's
claim `8d3c1b4fe24794c65672#1` as the GKE API served it on 2026-12-15 (`docs/evidence/ms5/blog_dynamic/api_capture.json` for the
history; the explanation and analyst blocks blanked). Not the deployed page: deploy on merge redeploys it after the PR.

| Case | File |
|---|---|
| Open claim, replay and published points | `replay_open_claim.jpg` |
| Hover in a week with no published value | `replay_open_claim_hover.jpg` |
| 390 px wide | `replay_open_claim_390px.jpg` |

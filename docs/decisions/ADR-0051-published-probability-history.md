# ADR-0051: Contract 1.5.0 serves the probabilities earlier weekly runs published (`dynamic.published`)

- Status: accepted 2026-12-08; amended 2026-12-15 (decision 5: the frontend also charts `dynamic.history`, labelled as a replay)
- Date: 2026-12-08
- Raised by: juyuanjuyuan, in `docs/worklog/juyuanjuyuan/1208.md` (entry "Claim page: chart of the claim's published probability over
  time"), from a teammate's request for a chart on the claim page
- Decided by: juyuanjuyuan (API stage owner, M3-05) on 2026-12-08 (option 1 of three put to them). The change is additive. emilyyyliuu
  (frontend owner, M4-06, the consumer) is tagged in PR #281.

## Context

- The claim page should show how a claim's probability that the guidance is met changed over time. Each point must be the value
  shown at that time, never recomputed later with later information.
- Contract 1.4.0 has `dynamic.history`: weekly snapshots from t0 to the serving date (median 20 points, max 96 on
  `serving_20261207_r1`). `src/predict/serve.py dynamic` recomputes them in every run with the current frozen B2p, from the current
  label store and processed run. They were never shown at their dates, and they change between runs. Across the six serving runs,
  99.3% of past points are the same, but 104 to 117 points per pair of runs moved (median |d| 0.019, max 0.26).
- What the weekly runs did publish is the latest point of each run's `predictions_dynamic.parquet` under
  `gs://claimledger/models/serving_*/` (create-only). Its `as_of` is per claim: the claim's latest weekly snapshot up to the run's
  date, which stays fixed once the expected release has passed. The table gives each run's latest date:

  | run | label run | dynamic as_of |
  |---|---|---|
  | `serving_20261124_r1`, `_r2` (identical dynamic tables) | `labels_20261124_r1` | 2026-11-20 |
  | `serving_20261126_r1`, `_r2` (dynamic tables differ; `_r2` was deployed) | `labels_20261126_r4`, `_r5` | 2026-11-24 |
  | `serving_20261130_r1` | `labels_20261130_r1` | 2026-11-30 |
  | `serving_20261207_r1` (served now) | `labels_20261207_r1` | 2026-12-04 |

  588 claim ids are in all of them. The bundle holds only the served run's table, so the earlier points are not reachable through the
  API.
- Every live claim was issued 2025-02-13 or later. Once one resolves it is a held-out claim, and the API withholds its predictions
  (ADR-0025). Resolved development claims never had a weekly probability.

## Options

1. **Published points only (chosen).** The bundle reads earlier serving runs' dynamic tables, and the claim item gets
   `dynamic.published`. It is honest by construction, but has few points today (at most three earlier ones plus the current), one more
   each Monday.
2. **Chart `dynamic.history` as it is.** No contract change and up to 96 points, labelled as recomputed. These are not the values
   that were shown at the time, and they move between runs.
3. **Both** (published points as dots over the recomputed line). Needs option 1's change and shows two series that can disagree.

## Decision

Option 1. Contract **1.5.0**, additive over 1.4.0 (`/v1` stays):

1. `DynamicProbability.published` (required, an array, oldest first) has one entry per earlier published `as_of`:
   `{as_of, horizon, p_fulfilled, model_version, serving_run}`. "Published" means written by a serving run to
   `gs://claimledger/models/serving_*/predictions_dynamic.parquet` (the create-only published layer), whether or not that run was
   deployed. When several runs published the same `as_of` for a claim, the first publication stays (a later run's value for that
   date is a recomputation). The exception is a rerun on the same day (`serving_<date>_r<N>` with a higher N), which replaces that
   day's earlier run, as `_r2` did on 2026-11-24 and 2026-11-26. Republished values that moved are counted in `bundle.json`. On the
   runs above, 14 claim-dates were republished on a later date, all with the same value (largest difference 6e-8). The current point
   is the `dynamic` block itself (`p_fulfilled`, `as_of`) and is not repeated in `published`.
2. It is filled only for claims served as **live** now. It is `[]` when the block is `withheld` (held-out claims, ADR-0025),
   `not_available`, or the claim is not live. Only `dynamic` has it: the analyst and combined blocks are unchanged.
3. `src/api/bundle.py --published <serving run dir> ...` reads each run's `manifest.json` (`run_id`, and the table's sha256 under
   `files`, checked) and `predictions_dynamic.parquet`, and writes `published.parquet`. A point is dropped, and counted by reason in
   `bundle.json`, when its claim is not served as live now, its `as_of` is not before the current `dynamic.as_of`, or it is before the
   claim's t0. A run without a dynamic table, or a sha256 mismatch, stops the build.
4. `deploy/cloudrun/deploy.sh bundle` passes `--published`. `PUBLISHED_RUNS` defaults to `auto`, which means every
   `gs://claimledger/models/serving_*` run that sorts before `SERVING_RUN`. It reads the bucket only.
5. `dynamic.history` stays in the contract, unchanged; the frontend does not chart it.

## Consequences

- The claim page can chart only values that were shown, with their run ids. The chart is short until more weekly runs exist.
- A resolved claim never shows a probability point. It is either held out (withheld) or never had a weekly probability.
- The bundle has one more file. Points are only kept for live claims, so `published.parquet` stays small (about 1,800 rows from the
  three earlier runs).
- The weekly run uses `deploy.sh` from its own image. It serves `published` only after that image is rebuilt from a commit with this
  change. Until then `published` is `[]` and the chart shows the current value alone.
- Updated: `docs/api/openapi.yaml`, `docs/api/README.md`, `src/api/README.md`, `src/frontend/README.md`, `docs/STATUS.md`, tests.

## Rollback plan

Build the bundle without `--published` (`PUBLISHED_RUNS=`). Every `published` is then `[]` and the chart shows the current value only.
Removing the field would be a breaking change (contract version 2, ADR-0021 decision 7), so it stays even if unused.

## Amendment (2026-12-15): the replay is charted too, labelled

- Decided by: the team, relayed by ewu18 on 2026-12-15 (`docs/worklog/ewu18/1215.md`): the claim page may chart `dynamic.history`
  as long as it is clearly labelled. Raised by the blog's example (`docs/evidence/ms5/blog_dynamic/README.md`): the published points
  start on 2026-11-20, so the page could not show how a claim's probability moved with its quarterly reports earlier in the year.
- Decision 5 now reads: `dynamic.history` stays in the contract, unchanged; the frontend charts it as a second series, the **replay**,
  next to the published points (option 3 above). The contract does not change (1.5.0).
- Labelling (`src/frontend/src/components/ProbabilityHistory.tsx`): a legend names both series ("Replayed: the current model, from the
  filings public each week (recomputed by every weekly run; not shown at the time)" and "Published: the value the app showed that
  week"); the replay is a grey line broken where the model horizon changes, the published values gold dots; the caption says the
  replay was not shown at the time and can move between runs; the hover readout and the two tables keep the series apart.
- The concern of option 3 stays true and is now stated on the page: the two series can disagree (a published value is never
  recomputed; the replay is, by up to the differences measured above). Held-out claims still show neither (ADR-0025).
- 2026-12-15: ADR-0052 (contract 1.6.0) adds `dynamic.events`, markers on this chart for the company's reports and later mentions of
  the same guidance; the two series and their labels are unchanged.

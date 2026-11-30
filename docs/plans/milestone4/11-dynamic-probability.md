---
title: Dynamic probability - update each open claim's probability as new point-in-time information arrives
plan_id: M4-11
milestone: 4
stage: predict
status: done
owner: longtimenos
reviewers: []
internal_due: 2026-11-23
depends_on: [M3-01, M3-04]
course_reqs: [C4.2]
proposal_refs: ["detailed proposal: predict open claims with calibrated uncertainty"]
created: 2026-11-12
updated: 2026-11-27
---

# M4-11 Dynamic probability

> Part of Milestone 4 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal

For every open claim, a probability that the guidance is met that is updated as new information becomes public after `t0` (later
guidance, reaffirmations, reported quarters), using only what was known on each date, brought from research onto `main`, compared with
the base rate and the t0 predictor on development, entered as a candidate in the M4-01 freeze and served through API v2. Each guidance version is its own claim: when a company revises its
guidance, the earlier and the revised guidance each keep their own prediction, at t0 and dynamic (team requirement, 2026-11-12). For the
earlier claim the revision is new information, never a replacement of its prediction.

## Requirement trace

- C4.2: the app shows the model's output; the dynamic probability is shown next to the t0 interval and the base rate.
- AGENTS.md section 5: point-in-time features only; development before 2025-01-01, held-out from 2025-01-01, read only through
  `split.read_split`; every variant reported.

## Current state (as of 2026-11-12)

- Research on `longtimenos/predict-asof-research` (not on `main`): snapshots of each claim at `t0` and 180, 90, 60, 30, 14, 7 and 1 days
  before the release; LightGBM per horizon type with calibration; features from later guidance, first-reported XBRL progress and
  same-quarter peers (`docs/evidence/ms3/predict_asof_results.md` on that branch). Its summary: at `t0` no skill beyond the base rate;
  30 days before the release the dynamic model beats the base rate on full-year claims.
- That branch ran one pre-registered evaluation on claims issued from 2025-01-01 (2026-11-06). For this model M4-02 is therefore not the
  first look at the held-out set; see Decisions.
- The team assigned this plan to longtimenos on 2026-11-12.
- The t0 predictor already predicts each guidance version separately (check of 2026-11-12 on `m304_v0_base_20261108_r1`): the 192 live
  claims of the 71 targets with more than one version (a different range, bound or operator for the same company, target period and
  quantity) each have their own prediction row, and so do the 1,250 development claims of such targets issued 2019-2024.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M4-11.1 | Port the snapshot builder and the dynamic model from the research branch onto `main` under `src/predict/`, reading the label store `labels_20261106_r1` (or its successor) through `split.read_split`; tests offline | code + tests | none | done 2026-11-17 (`docs/worklog/longtimenos/1117.md`; `src/predict/dynamic.py`) |
| M4-11.2 | Point-in-time tests: no feature dated after its snapshot date; later guidance linked only when accepted before the snapshot | tests | none | done 2026-11-17 (`tests/predict/test_dynamic.py`) |
| M4-11.3 | Development evaluation by snapshot horizon (t0, 90, 30, 7 days before the release) against the base rate and the t0 predictor, on the rolling folds of M3-04; every variant reported | results file | none | done 2026-11-17 (`docs/experiments/m4-11-dynamic-probability.md`) |
| M4-11.4 | Enter the dynamic model as a declared candidate in the M4-01 experiment matrix before its runs, so the 11-23 freeze covers it | M4-01 matrix row | none | done 2026-11-18 (B2 `tpfnt_dyn_xg_px_cons` and B2p `tpfnt_dyn_xg` in the protocol's group B; `docs/worklog/longtimenos/1118.md`, PR #166) |
| M4-11.5 | Output fields for API v2 (probability, as-of date, what changed since the previous snapshot), agreed with the M4-05 owner before the contract freeze on 2026-11-17 | contract fields | none | done 2026-11-27: ewu18 (M4-05 owner) agreed the 1.2.0 `dynamic` fields and `family_probability` unchanged on 2026-11-24, after the planned 2026-11-17 date ([#176 comment](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/pull/176#issuecomment-7143945190); `docs/api/contract-1.3-draft.md` question 2), and `analyst_probability` / `combined_probability` in the review on PR #232 (2026-11-27); [entry](../../worklog/longtimenos/1127.md) "M4-11.5 closed". Before: fields drafted 2026-11-17, redrafted 2026-11-18 for B2 per horizon in `src/predict/README.md`. 2026-11-24: B2p served on `labels_20261124_r1` (`models/serving_20261124_r1/`), and the API bundle carries the fields; [entry](../../worklog/longtimenos/1124.md) "Serving predictions for live claims (continued)", PR #223 |
| M4-11.6 | Serve three probabilities per live revenue claim (B2p; ADR-0041's consensus-only model; B2) in the weekly cloud run, with a freshness gate set on development before serving | serving code, gates, API 1.3.0 tables | WRDS pulls to the private bucket; GCP VMs | done (served by the weekly cloud run since 2026-11-27, `serving_20261126_r2`, revision `claimledger-api-00017-cel`; [entry](../../worklog/longtimenos/1126.md) "M4-11.6 and M5-04.9 (continued)"; gates set 2026-11-25 from `docs/evidence/m4/analyst_serving/staleness.json`: analyst number while the consensus is at most 120 days old and the release at most 90 days away, combined while at most 60 days; [entry](../../worklog/longtimenos/1125.md) "M4-11.6 (continued)", PR #232) |

## Acceptance

- `uv run --project src/predict pytest tests/predict -q` passes with the new tests; skipped count stated.
- The development results file shows each horizon with n, the base rate and the t0 predictor on the same claims.
- For every target with more than one guidance version, each version has its own prediction, at t0 and dynamic, in the output and in API v2.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | Later guidance can be linked to its first claim with the label store's `claim_key` | count of linked mentions per claim on development |
| 2 | Snapshot features need no data source outside `processed/`, the label store and the extraction records (no prices) | feature list against AGENTS.md section 5 |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| Held-out set already used once for this model (research branch, 2026-11-06) | report M4-02 results with that disclosure; exclude the dynamic model from the held-out claims of M4-02 and evaluate it on the prospective set (D13) only | report with the disclosure, as ADR-0015 did for the LLM baseline; protocol D-3, confirmed by the team (relayed by longtimenos, 2026-11-20): eligible with disclosure | decided before M4-02 runs (AGENTS.md section 6 item 6) |
| Showing the dynamic probability (protocol section 6 item 7, D-4) | every horizon; only at horizons where B2 beats the base rate in Brier and ECE | every horizon, next to the base rate (longtimenos, 2026-11-18; confirmed by the team, relayed by longtimenos on 2026-11-20) | B2 is shown at t0 too. On `labels_20261123_r2`, with withdrawn claims as not fulfilled (M4-01 re-freeze), its Brier is lower than the base rate's at all four points, and at t0 its ECE is 0.040 against the base rate's 0.047 |
| D27 analysts' consensus as the benchmark (ADR-0041, accepted 2026-11-23: the default) | keep the required baselines only; the consensus as a research benchmark | benchmark; I/B/E/S and CRSP features may feed the served model, which shows only its probability | the development comparison adds a consensus-only model and the dynamic model with consensus features; B2 is chosen on development among models with and without consensus and price features (M4-11.4); the headline comparison is fixed by ADR-0041 |

## Risks and fallbacks

- Porting takes longer than planned: freeze the t0 predictor alone on 2026-11-23 and serve the dynamic probability in MS5.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-11-12 | paranxia919 (agent session) | follow | Plan created from the team's MS4 split of 2026-11-12; owner longtimenos. |
| 2026-11-12 | longtimenos (owner; agent session) | modify | Team requirement of 2026-11-12: each guidance version keeps its own prediction (Goal, Current state, Acceptance). Tasks, status, dates and dependencies unchanged. |
| 2026-11-17 | longtimenos (owner; agent session) | follow | Work started (`docs/worklog/longtimenos/1117.md`, branch `longtimenos/predict-m4-11-dynamic`): status `in-progress`, M4-11.1 `in-progress`. Tasks, dates and dependencies unchanged. |
| 2026-11-17 | longtimenos (owner; agent session) | follow | M4-11.1-.3 done (`docs/worklog/longtimenos/1117.md`); M4-11.5 fields drafted for the M4-05 owner; M4-11.4 waits for the M4-01 protocol file (`docs/experiments/ms4-predictor-protocol.md`, M4-01.1). |
| 2026-11-17 | longtimenos (agent session) | modify | D27 (ADR-0041, proposed) added to Decisions for the auditor. Tasks, dates and owner unchanged. |
| 2026-11-18 | longtimenos (agent session) | modify | D27 revised (ADR-0041, still proposed): licensed features may feed the served model, which shows only its probability; the prospective-set headline is against B1, with B0 also reported. Tasks, dates and owner unchanged. |
| 2026-11-18 | longtimenos (owner; agent session) | follow | M4-11.4 done: B2 and B2p declared in the M4-01 protocol, TabPFN per horizon chosen on development by a rule fixed beforehand (PR #166). Plan status unchanged: M4-11.5 is open. |
| 2026-11-18 | longtimenos (owner; agent session) | modify | Decisions for the auditor: protocol D-3 (eligible) and D-4 (shown at every horizon) as longtimenos proposes them; the team confirms. M4-11.5 fields redrafted for B2 per horizon. Tasks, dates and owner unchanged. |
| 2026-11-18 | longtimenos (owner; agent session) | follow | Freeze entry point for B2 and B2p (`src/predict/freeze.py`) and development checks A and B done (`docs/worklog/longtimenos/1118.md`, PR #171); the frozen bundles wait for protocol D-1. Plan status unchanged: M4-11.5 is open. |
| 2026-11-18 | longtimenos (owner; agent session) | follow | Protocol D-1 decided by longtimenos (the team confirms): the M4-01 run of B2 and B2p and the frozen bundles use the M4-14.3 label run. Plan status unchanged. |
| 2026-11-21 | longtimenos (owner; agent session) | follow | Protocol D-3 and D-4 confirmed by the team (relayed by longtimenos, 2026-11-20); Decisions rows updated. B2 and B2p run as M4-01 group B on `labels_20261120_r6`. The pooled-vs-split re-test keeps the split. The B2 and B2p bundles are frozen, local only (`docs/worklog/longtimenos/1121.md`, PR pending). Tasks, dates and owner unchanged; M4-11.5 is open. |
| 2026-11-21 | longtimenos (owner; agent session) | follow | M4-01 group B rerun with withdrawn claims as not fulfilled (protocol section 2): B2 and B2p beat the base rate at all four points and the split stays. The B2 and B2p bundles are refitted under this rule (local only). The Decisions row now quotes the rerun's ECE (`docs/worklog/longtimenos/1121.md`, PR pending). Tasks, dates and owner unchanged; M4-11.5 is open. |
| 2026-11-23 | longtimenos (agent session) | follow | D27 decided: ADR-0041 accepted by longtimenos after asking the team; the decision row says so. Tasks, dates and owner unchanged. |
| 2026-11-23 | longtimenos (owner; agent session) | follow | M4-01 re-freeze on `labels_20261123_r2`: B2 and B2p beat the base rate at all four points and the split stays; the bundles are refitted, B2p published as `m401_B2p_frozen_20261123_r1` (B2 local). The Decisions row quotes the new ECE (`docs/worklog/longtimenos/1123.md`). Tasks, dates and owner unchanged; M4-11.5 is open. |
| 2026-11-24 | longtimenos (owner; agent session) | follow | B2p served on `labels_20261124_r1` (`models/serving_20261124_r1/`; `docs/worklog/longtimenos/1124.md`, entry "Serving predictions for live claims (continued)"); the M4-11.5 row says so. M4-11.5 stays open until the M4-05 owner agrees the fields. Plan status unchanged. |
| 2026-11-25 | longtimenos (owner; agent session) | modify | Task M4-11.6 added on longtimenos' decision of 2026-11-24 (three probabilities in the API, all steps in the cloud). Plan status, dates and owner unchanged. |
| 2026-11-27 | longtimenos (owner; agent session) | follow | ADR-0041's addendum of 2026-11-24 (M4-11.6: licensed data in the weekly cloud run, three probabilities) accepted after juyuanjuyuan's review of PR #232. Tasks, dates and owner unchanged. |
| 2026-11-27 | longtimenos (owner; agent session) | follow | M4-11.5 done: the M4-05 owner (ewu18) agreed the fields (#176 comment of 2026-11-24; review on PR #232). Every task is done, so the plan status is `done`; index and roadmap rows synced. |

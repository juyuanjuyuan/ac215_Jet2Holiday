---
title: Outcome predictor experiments, ablations and candidate freeze
plan_id: M4-01
milestone: 4
stage: predict
status: done
owner: ewu18
reviewers: []
internal_due: 2026-11-23
depends_on: [M3-01, M3-03, M3-04, M4-14]
course_reqs: []
proposal_refs: ["ADR-0005: single numerical outcome task", "M3-04: development folds, predictor and uncertainty calibration"]
created: 2026-10-08
updated: 2026-11-24
---

# M4-01 Outcome predictor experiments, ablations and candidate freeze

> Part of this milestone ([index](README.md), [roadmap](../README.md)). Synchronize headers, index and roadmap in the same PR (AGENTS.md section 9). Scope decision: [ADR-0005](../../decisions/ADR-0005-single-outcome-task.md).

## Goal

Select and freeze a supported outcome predictor using development data only, with a small predeclared comparison of model/feature/calibration variants. Use the M2-09 numeric baselines as the development reference; the ordinary LLM on structured claims is a reference baseline in M4-02 only.

## Requirement trace

- Project experiment plan for the sole learned task (ADR-0005). Final held-out evaluation is M4-02, never a selection dataset.
- Compare realized numerical outcomes with XBRL labels; probability and uncertainty metrics supplement numerical prediction metrics.

## Current state (as of 2026-11-24)

- **Done (2026-11-24).** Protocol `docs/experiments/ms4-predictor-protocol.md` (M4-01.1); every declared run on the final label run
  `labels_20261123_r2` with the earlier runs still reported (M4-01.2-.5; `docs/experiments/ms4-predictor.md`, section 11, and
  `docs/experiments/m4-11-dynamic-probability.md`): group A keeps A0, B2 and B2p beat the base rate at all four points. Frozen on
  2026-11-23 (M4-01.6, `docs/evidence/ms4/freeze_20261123/`). The held-out scoring of the candidates is M4-02's.
- 2026-11-12: the dynamic probability (M4-11, longtimenos) enters this plan's experiment matrix as a declared candidate, so the 2026-11-23 freeze covers it.
- Inputs used: M3-04's outcome predictor, chronological development folds and conformal calibration; M2-09's numeric baselines on development (its ordinary LLM outcome baseline is scored in M4-02); M3-02's structured claims.
- D8 supplies the outcome architecture (decided 2026-11-11, ADR-0028: quantile LightGBM with split-conformal intervals per claim kind), D10 the experiment budget (USD 10 for cloud jobs in MS4, CPU only, 30-minute limit, ADR-0039), and D5 the cap on LLM API calls (USD 100 in total in MS4, ADR-0039).
- 2026-11-12, team decisions relayed by longtimenos:
  - each guidance version (a different range, bound or operator for the same company, target period and quantity) is its own claim and keeps its own prediction, made at its own t0; a revision never replaces the earlier version's prediction. The M3-04 v0 predictor already does this (M4-11, Current state);
  - a withdrawn claim counts as `not_fulfilled` in binary labels and evaluation, with the count reported (ADR-0035);
  - directional verdicts (`dir_verdict`, ADR-0027) may be used as training data; how, and on which claims, is this plan's design, with every variant reported;
  - the Philadelphia Fed real-time macro data are an approved source, used with the vintage known at t0 (ADR-0038), so `base+macro` may be a declared candidate.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M4-01.1 | Pre-register a compact outcome experiment matrix: simple/quantile models, claim fields only vs plus t0 history, calibration choices, fixed seeds and time-ordered validation. Select by a declared numeric metric such as pinball loss, subject to coverage/minimum-n gates; simpler model breaks ties | `docs/experiments/ms4-predictor-protocol.md` | none | done ([entry](../../worklog/ewu18/1117.md), PR #163; protocol proposed, runs wait for the team's confirmation of its decisions D-1 to D-4) |
| M4-01.2 | Run configurations through the existing predictor pipeline; log dataset/split hashes, extraction version, seed, code, targets/units, numerical/probability metrics, time and cost | predictor configs + tracked runs | **[SIDE EFFECT]** Vertex spend under D10 if used | done: code for A2-A5, A7, withdrawn handling, Murphy decomposition and seed check, merged into `main` through #164 (PR #186, [1120](../../worklog/longtimenos/1120.md)); each run logs its dataset and split hashes, extraction runs, seed, code commit, metrics and time (`run.json`); the runs are M4-01.3's (longtimenos, agreed by ewu18 2026-11-20) |
| M4-01.3 | Execute only the predeclared development runs; record every run including failures; compare with the M2-09 numeric baselines on the same rows; the LLM outcome baseline is not scored on development (team decision of 2026-10-17) and is scored only in M4-02 | experiment table | capped compute/API spend | done: groups A and B run on D-1's `labels_20261123_r2` (2026-11-23, all 350 companies), with withdrawn claims as longtimenos decided (D-2 changed: group A fits them with their reported value; group B scores them as not fulfilled, protocol section 2). Group A: section 6 keeps A0, since A1 fails the 2022 coverage gate (`docs/experiments/ms4-predictor.md`, section 11). Group B: B2 and B2p beat B0 at all four points, B1 (A0) shows no demonstrated gain, the seed check is stable, the split stays (`docs/experiments/m4-11-dynamic-probability.md`). The earlier runs on `labels_20261120_r6` (first runs, which selected A1, and the 2026-11-21 reruns) stay reported. Every run is recorded ([1120](../../worklog/longtimenos/1120.md), [1121](../../worklog/longtimenos/1121.md), [1123](../../worklog/longtimenos/1123.md); PRs #196, #197, #199, #211, #218) |
| M4-01.4 | Analyze performance and uncertainty versus baselines, by family/year with n; distinguish zero-shot/few-shot prediction from trained prediction and preprocessing errors | `docs/experiments/ms4-predictor.md` | none | done: sections 5-7 of `docs/experiments/ms4-predictor.md` compare with the M2-09 baselines on the same claims and report coverage by year and breakdowns with n (first runs, reruns and the r2 runs of section 11). The zero-shot LLM comparison is scored in M4-02 only (team decision of 2026-10-17); the analysis of preprocessing errors is not done, because the team decided on 2026-11-12 that there are no human checks |
| M4-01.5 | Ablations: remove company history, remove prior resolved track record, compare calibration choices. Do not alter target labels or split per variant; prompt experiments use development rows only | ablation table | declared compute budget | done 2026-11-21: section 4 of `docs/experiments/ms4-predictor.md`, A2 (no XBRL revenue history), A3 (no track record), A4 (conformal pooled over kinds) and A5 (no conformal step) next to A0, in the first runs and the reruns ([1120](../../worklog/longtimenos/1120.md), [1121](../../worklog/longtimenos/1121.md)) |
| M4-01.6 | Freeze predictor artifact/hash, training/calibration versions, feature builder, and extraction model/prompt/example/schema hashes. Publish any batch extraction/label-store updates create-only before M4-02; freeze LLM outcome baseline configuration too | `data_versions.yaml`, model card, immutable manifests | **[SIDE EFFECT]** publication; D17 approval | done 2026-11-23 (re-freeze on `labels_20261123_r2`): A0 `m401_A0_frozen_20261123_r1` and B2p `m401_B2p_frozen_20261123_r1` published create-only to `gs://claimledger/models/` (sha256 read back); B2 `m401r2_freeze_B2` stays local (licensed data); freeze manifest `docs/evidence/ms4/freeze_20261123/` (inputs, extractor and LLM-baseline hashes); `data_versions.yaml` layers `model`, `model_b2p`, `model_b2`. It replaces the freeze of 2026-11-21 on `labels_20261120_r6` (PR #200) ([entry](../../worklog/longtimenos/1123.md); PR #218) |

## Acceptance

- Every comparison uses declared development folds and actual XBRL numerical labels; outcome-heldout never used for choices.
- Candidate hashes include preprocessing version so results are attributable to one pipeline.
- Report numerical loss, coverage/width and available probability calibration; LLM point estimates are not presented as calibrated probabilities.
- Local reproduction from manifests meets recorded tolerances; no hidden runs or silently altered label definitions.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | Development sample supports the comparison | counts/intervals by family and chronological fold |
| 2 | Predictor pipeline can reproduce configuration | M3-03 command and tolerance |
| 3 | LLM baselines have eligible held-out outcomes after their documented pretraining cutoff (ADR-0013) | cutoff filter and comparison-set manifest |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| Experiment size | small declared set; larger tuning search | small set supported by n and D10 | experiment count follows sample support and the approved budget |
| D8 outcome architecture | structured quantile model; separately specified text-aware outcome model | structured model | compare candidate architectures on the same numerical target and declared development folds. Decided for MS3 by ADR-0028 (2026-11-11), the reference for these comparisons |
| D27 analysts' consensus as the benchmark (ADR-0041, accepted 2026-11-23: the default) | keep the required baselines only; the consensus as a research benchmark | benchmark; I/B/E/S and CRSP features may feed the served model, which shows only its probability | the freeze also compares the candidates with the consensus-only model on the development folds; B2 may use consensus and price features (M4-11.4) |

## Risks and fallbacks

- Too few rows to distinguish variants: report no demonstrated improvement and retain the simpler baseline.
- A change in extraction alters labels/features: publish a new version and repeat development validation before final freeze.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-17 | ewu18 (M2-09 owner; team decision) | modify | M4-01.3 compares with the M2-09 numeric baselines; the LLM outcome baseline has no eligible development rows and is scored only in M4-02. |
| 2026-10-17 | ewu18 (M2-09 owner; team discussion) | modify | M4-01.3 and assumption 3 follow ADR-0013 (proposed): LLM eligibility by documented pretraining cutoff; the LLM baseline stays off development by team decision. |
| 2026-11-11 | longtimenos (M3-04 owner; agent session) | modify | D8 decided by the team (ADR-0028): current state and the D8 decision row name the decided architecture as the reference for M4-01's comparisons. Tasks, status and dates unchanged (`docs/worklog/longtimenos/1111.md`). |
| 2026-11-12 | paranxia919 (agent session) | follow | Owner set to ewu18 by the team's MS4 split of 2026-11-12 (was TBD). M4-11 (dynamic probability) enters the experiment matrix as a declared candidate. |
| 2026-11-12 | ewu18 (agent session) | follow | D26 decided by the team (ADR-0032): claims beyond GAAP/XBRL revenue are verified with sources beyond XBRL, each verdict with `verdict_source`. No task, owner, date or dependency changed here; the work is planned in its own tasks. |
| 2026-11-12 | longtimenos (team decisions; agent session) | follow | Current state: each guidance version keeps its own prediction; withdrawn counts as `not_fulfilled` (ADR-0035); `dir_verdict` may be used as training data (ADR-0027); macro data approved with the vintage known at t0 (ADR-0038); D5 and D10 caps (ADR-0039). Tasks, owner, dates and dependencies unchanged. |
| 2026-11-17 | ewu18 (agent session) | follow | M4-01.1 done: `docs/experiments/ms4-predictor-protocol.md` written before any run (group A candidates A0-A7, group B with the M4-11 dynamic model as declared row B2, selection rule and gates, held-out disclosure; runs wait for D-1 to D-4); plan status `in-progress`. Tasks, owner, dates and dependencies unchanged. |
| 2026-11-17 | longtimenos (agent session) | modify | D27 (ADR-0041, proposed) added to Decisions for the auditor. Tasks, dates and owner unchanged. |
| 2026-11-18 | longtimenos (agent session) | modify | D27 revised (ADR-0041, still proposed): licensed features may feed the served model, which shows only its probability; the prospective-set headline is against B1, with B0 also reported. Tasks, dates and owner unchanged. |
| 2026-11-18 | longtimenos (agent session) | follow | Protocol section 10: longtimenos' proposals for D-3 (A1 and B2 eligible) and D-4 (the dynamic probability shown at every horizon; section 6 item 7 rewritten); the team confirms before the first run. Tasks, dates and owner unchanged. |
| 2026-11-18 | longtimenos (agent session) | modify | Protocol D-1 decided by longtimenos (the team confirms): the label run is M4-14.3's, so `depends_on` adds M4-14 (index and roadmap rows too). Tasks, dates and owner unchanged. |
| 2026-11-20 | longtimenos (`src/predict` owner; agent session) | follow | M4-01.2 `in-progress`: the code the protocol's section 8 assigns to M4-01.2 (A2-A5, A7, withdrawn claims as not fulfilled, Murphy decomposition, seed check) is on branch `longtimenos/predict-m4-01-variants` (`docs/worklog/longtimenos/1120.md`); no run was made, the runs stay with ewu18. Tasks, owner, dates and dependencies unchanged. |
| 2026-11-20 | longtimenos (agent session; M4-01 runs agreed by ewu18) | follow | M4-01.3 `in-progress`, group A done. The team confirmed D-1 to D-4, and ewu18 agreed that longtimenos runs M4-01 (relayed by longtimenos), so M4-01.2's cell no longer says the runs stay with ewu18. Ran A0-A7 on `labels_20261120_r6` with withdrawn claims as D-2 says, recording every run (`docs/evidence/ms4/predictor/`). Section 6 selects A1 (`base+macro`); the seed check kept the sign (`docs/experiments/ms4-predictor.md`, `docs/worklog/longtimenos/1120.md`). Replacing A0 needs a new ADR and model run id (protocol section 6, item 5) before the freeze (M4-01.6). Tasks, owner, dates and dependencies unchanged. |
| 2026-11-21 | longtimenos (agent session) | follow | Protocol D-1 to D-4 confirmed by the team (relayed by longtimenos, 2026-11-20); longtimenos runs M4-01 with ewu18's agreement. M4-01.3: group B on `labels_20261120_r6` done. B2 and B2p beat B0 at all four points; the seed check is stable; the pooled-vs-split re-test keeps the split. Withdrawn claims are left out, a deviation from protocol section 2 open for the team. M4-01.6: B2 and B2p bundles fitted (local only). Owner, dates and dependencies unchanged (`docs/worklog/longtimenos/1121.md`, PR pending). |
| 2026-11-21 | longtimenos (agent session) | follow | longtimenos changed protocol D-2 without waiting for ewu18: a withdrawn claim enters group A's fitting and value metrics with its reported value. Group B was rerun with withdrawn claims as not fulfilled, ending its deviation. M4-01.3 reruns: group A keeps A0 (A1 fails the 2022 coverage gate); group B's B2 and B2p beat B0 at all four points. M4-01.6: B2 and B2p bundles refitted (local only); A0's freeze pending. Owner, dates and dependencies unchanged (`docs/worklog/longtimenos/1121.md`, PR pending). |
| 2026-11-21 | longtimenos (agent session) | follow | M4-01.6 done: A0 (fitted under D-2 as changed, new run id `m401_A0_frozen_20261121_r1`) and B2p published create-only to `gs://claimledger/models/`; B2 stays local because its context holds licensed data. Freeze manifest and `data_versions.yaml` entries added. Owner, dates and dependencies unchanged; the plan stays `in-progress` (`docs/worklog/longtimenos/1121.md`). |
| 2026-11-21 | longtimenos (agent session) | follow | Plan maintenance: M4-01.5 done (A2-A5 in section 4 of `docs/experiments/ms4-predictor.md`); M4-01.4 `in-progress` (baselines, coverage by year and breakdowns written; the zero-shot comparison is M4-02's, and preprocessing errors are not analysed). Plan status, owner, dates and dependencies unchanged. |
| 2026-11-23 | longtimenos (agent session) | follow | D27 decided: ADR-0041 accepted by longtimenos after asking the team; the decision row says so. Tasks, dates and owner unchanged. |
| 2026-11-23 | longtimenos (agent session) | follow | Re-freeze on `labels_20261123_r2` (D-1 changed by longtimenos on 2026-11-23, before any run on it): M4-01.3 groups A and B rerun (A0 stays; B2 and B2p beat B0 at all four points; the split stays); M4-01.6 done again: A0 and B2p published under new run ids, B2 local, the 2026-11-21 freeze superseded (`docs/worklog/longtimenos/1123.md`). Plan status, owner, dates and dependencies unchanged. |
| 2026-11-24 | longtimenos (agent session; did the M4-01.2-.5 work, on longtimenos' request) | follow | M4-01.2, M4-01.3 and M4-01.4 `done` (their work was finished on 2026-11-23; M4-01.4's zero-shot LLM comparison is M4-02's and its preprocessing-error analysis is not done by the team decision of 2026-11-12). All six tasks done, so the plan is `done`; current state rewritten; index and roadmap rows synced. Owner, dates and dependencies unchanged. |

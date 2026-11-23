# Milestone 3 — a working backend (due Thu 2026-11-12, 10:00 PM ET)

Index of the MS3 plans. Roadmap: [`../README.md`](../README.md). Course page: https://harvard-iacs.github.io/2026-AC215/milestone3/ (fetched 2026-10-08).
**Sync rule:** a change here and a change in the roadmap or in a plan file go in the same PR (AGENTS.md section 9).

Course goal: integrate the model into a running system: advanced training workflows (W&B, serverless training on Vertex AI, multi-GPU if applicable), serverless deployment (Cloud Run / Cloud Functions), an ML workflow on Vertex AI Pipelines, basic production monitoring, and a working, tested API. Submit on branch `milestone3`; full commit hash on Canvas.
Project goal for MS3 (ADR-0005): LLM few-shot batch extraction; resolver with numerical XBRL label store; the sole trained outcome predictor with uncertainty, compared with the ordinary LLM baseline; Vertex training/pipeline tracked in W&B; API on Cloud Run.

M3-05 specifies numerical targets, units, periods and prediction/actual roles in the API contract and tests. Open-claim inputs contain contemporaneous information; later XBRL actuals remain on resolved claim detail.

2026-10-15: owner approved the 22-indicator original-provider table ([ADR-0009](../../decisions/ADR-0009-first-tier-macro-acquisition.md), D21). Acquisition evidence is linked from M5-09.2; other 5 first-tier indicators deferred. The revised-value feature policy is **TBD** (D23), before M3-04 feature construction. Align by publication date, not reference month; historical vintages remain incomplete and no macro feature builder/training has run.

## Course requirements and where each is covered

| Id | Course requirement (page text, shortened) | Covered by | Evidence at submission |
|---|---|---|---|
| C3.1 | Experiment tracking with W&B or an equivalent | M3-03, M3-04 | W&B run link and screenshot in `docs/evidence/ms3/` |
| C3.2 | Serverless training on Vertex AI (or a documented equivalent); at least one training run logged and reproducible | M3-03 (job), M3-04 (outcome predictor) | Vertex job id, log, reproduction command in README |
| C3.3 | If applicable: multi-GPU or distributed training | M3-03.9 (state applicability for the actual outcome model) | paragraph in README |
| C3.4 | Deploy the model or API on Cloud Functions or Cloud Run; reachable by the public or by teaching staff; document configuration and redeploy | M3-05 | service URL, `deploy/cloudrun/`, README "Deploy" |
| C3.5 | At least one automated ML pipeline on Vertex AI Pipelines (or equivalent) covering preprocessing, training and/or evaluation | M3-03 | pipeline definition, run id, graph screenshot |
| C3.6 | Basic monitoring: logging at minimum (Cloud Logging or equivalent), documented access; document what is monitored | M3-05 | README "Monitoring" with queries |
| C3.7 | A functional API exposing the model's predictions; documented endpoints, formats, example requests; unit or integration tests | M3-05, M3-04 | OpenAPI file, curl examples, test output |
| C3.8 | README: how to reproduce training runs, deploy the service, run the ML pipeline, access the API; highlight additions relative to MS2 | M3-06 | root README |
| C3.9 | Evidence: screenshot of a W&B-tracked run; screenshot of the deployed service answering a request (for example `curl`) | M3-06 | `docs/evidence/ms3/` |
| C3.10 | Branch `milestone3`; commit hash on Canvas by 10:00 PM ET 2026-11-12; 15-minute TF presentation and Q&A; every member answers on all parts | M3-06 | branch, tag `ms3-submit`, slides outline |

No rubric is published for MS3 either: ask the TF (M3-06.1).

## Plans

| Plan | File | Stage | Owner | Internal due | Depends on | Status |
|---|---|---|---|---|---|---|
| M3-01 Resolver v1 - tiers, claim lineage, withdrawn detection, label store and splits | [`01-resolver-v1-and-label-store.md`](01-resolver-v1-and-label-store.md) | resolve | ewu18 | 2026-11-03 | M2-06, M3-02 | done |
| M3-02 LLM few-shot batch extraction and quality control | [`02-llm-batch-extraction.md`](02-llm-batch-extraction.md) | extract | paranxia919 | 2026-11-02 | M2-04, M2-05 | done |
| M3-03 Outcome training, experiment tracking and Vertex pipeline | [`03-vertex-pipeline-and-tracking.md`](03-vertex-pipeline-and-tracking.md) | mlops | emilyyyliuu | 2026-11-06 | M2-01, M2-02, M2-03, M3-01, M3-04 | done |
| M3-04 Outcome predictor v0 with numerical targets and conformal intervals | [`04-predictor-v0-conformal.md`](04-predictor-v0-conformal.md) | predict | longtimenos | 2026-11-05 | M3-01, M2-09 | done |
| M3-05 Prediction API v1 on Cloud Run with Cloud Logging, tests and documented redeploy | [`05-api-cloud-run-monitoring.md`](05-api-cloud-run-monitoring.md) | api/mlops | juyuanjuyuan | 2026-11-11 | M2-07, M3-04 | done |
| M3-06 MS3 README, evidence, submission and TF presentation | [`06-delivery-and-presentation.md`](06-delivery-and-presentation.md) | docs | paranxia919 | 2026-11-11 | M3-01, M3-02, M3-03, M3-04, M3-05 | in-progress |

## Proposed schedule (23 days from the MS2 deadline)

| Date | What must be true |
|---|---|
| Wed 10-21 - Tue 10-27 | MS2 retrospective (what slipped, into which MS3 plan). Audit the MS3 plans; decide D4, D5 inference caps, D6, D7, D8 outcome architecture, D10, D11, D17 (by 10-27; D6 from the count study M3-01.10). W&B project, Artifact Registry and service accounts requested (approval). Resolver v1 started. |
| Wed 10-28 - Tue 11-03 | A "hello world" API on Cloud Run (so deployment problems show up early); Vertex pipeline run end to end on the predictor (CPU, cheap); few-shot extraction configuration/audit frozen and batch output reviewed; trained outcome predictor smoke run. Resolver v1 and label store done (11-03). |
| Wed 11-04 - Sun 11-08 | Outcome model/baseline comparison; predictor v0 with conformal; API wired to labels and predictor; monitoring; tests at >= 50% coverage on `src/api`. |
| **Mon 11-09** | **Code freeze.** |
| Tue 11-10 - Wed 11-11 | Cold run on a clean machine following the README; evidence; slides; teach-back. Tag `ms3-submit` on `milestone3` on 11-11. |
| Thu 11-12 | Submit the hash on Canvas by 12:00 ET. |

## Scope tiers (cut from the bottom)

| Tier | Tasks |
|---|---|
| Course minimum | M3-03 outcome tracking/training/pipeline/reproduction and C3.3 applicability; M3-04 trained model/artifact; M3-05/06; M3-01 split and label-store schema |
| Project work | M3-02 capped batch inference/quality; resolver lineage/tiers/audits; predictor conformal/calibration and development evaluation |
| Stretch | extra prompt/feature/calibration comparisons; richer source coverage |

Cut extra variants before data quality, leakage checks, trained-model evidence or API integration. Extraction uses batch inference; C3.3 applicability follows the outcome architecture. Held-out outcome data is untouched in MS3.

## Exit checklist

- [ ] `milestone3` is a snapshot of a `main` commit; tag `ms3-submit`.
- [ ] A W&B run (config, seed, data versions, code commit, metrics) and a Vertex AI job (id, region, machine type, duration, cost) exist and the logged configuration was re-run once from the README with the metric inside the stated tolerance (a second person is optional).
- [ ] A Vertex AI Pipeline run exists (id, graph screenshot) with data-prep (leakage assertions), train, evaluate and export steps.
- [ ] The Cloud Run URL answers `/health` and a prediction request; `curl` output and screenshot are in `docs/evidence/ms3/`; redeploy and rollback are documented.
- [ ] Logs are reachable by the documented command; "what is monitored, where to look" is written.
- [ ] `uv run --project src/<stage> pytest tests/<stage> -q` for each stage: passed / failed / **skipped** quoted; API coverage number quoted.
- [ ] Leakage tests pass: split boundary, purge, no feature timestamp after `t0`, held-out untouched (assert).
- [ ] README: reproduce training, deploy, run the pipeline, access the API; "changes since MS2".
- [ ] ADRs for D4, D5 provider/caps (extraction: ADR-0017), D11 (ADR-0024, MS3 part), D17 (ADR-0017), ADR-0005 and the proposition schema; `docs/STATUS.md` rows current; costs recorded.
- [ ] Known gaps written (not built, not run, not verified).

## Audit status

| Item | State |
|---|---|
| All six plans | M3-05 `done` since 2026-11-09 (all seven tasks; ADR-0021 accepted; `docs/worklog/juyuanjuyuan/1109.md`), started 2026-11-03 (PR #94); M3-01 `done` since 2026-11-12 (ewu18; .2-.8, .10, .11 done; .9 cut (no human checks); .1 and the capex half of .4 moved to M4-14; label runs up to `labels_20261112_r3`, `docs/worklog/ewu18/1112.md`); M3-03 `done` since 2026-11-11 (.3 and .6 cut for MS3, `docs/worklog/emilyyyliuu/1111.md`; built and run in PRs #111 and #116); M3-04 `done` since 2026-11-11 (all seven tasks: .2, .4 and .7 in `docs/worklog/longtimenos/1108.md`, PR #113; .6 in `docs/worklog/longtimenos/1110.md`, PR #120; .1, .3 and .5 in `docs/worklog/longtimenos/1111.md`; D8 decided by ADR-0028); M3-06 `in-progress` since 2026-11-11 (owner paranxia919, claimed in `docs/worklog/paranxia919/1111.md`); M3-02 `in-progress` since 2026-11-11 (.1, .3, .4, .6 done, .5 cut, .2 deferred to MS4, .10 waits for D7; `docs/worklog/paranxia919/1111.md`); scope updated by ADR-0005. Owners assigned by the team 2026-10-29: M3-01 ewu18, M3-02 paranxia919, M3-03 emilyyyliuu, M3-04 longtimenos, M3-05 juyuanjuyuan; M3-06 paranxia919 (claimed 2026-11-11) |
| Decisions needed before building | D7 decided 2026-11-12 (`src/process` owner, ADR-0030: the R2 revenue guard). D6 decided 2026-11-12 (team, ADR-0029: gross margin second, capex third with the next processed run); C3.3 applicability in M3-03.9 (done). D8 decided 2026-11-11 (team, ADR-0028: quantile LightGBM with split-conformal intervals per claim kind). D4 (W&B) and D10's Vertex line (CPU only, USD 10) decided 2026-11-08 (team, ADR-0026). Decided 2026-10-27 by ADR-0017: D5 for extraction (A1-A4) and D17 (C2). D10 Cloud Run line decided 2026-11-06 (USD 10, roadmap D10 row). D11 decided for MS3 2026-11-07 (ADR-0024: public read-only API, accepted by the TF). Every decision in M3-04, D8 included, is made by the whole team (team decision 2026-10-29) |
| D25 company set | decided 2026-10-29 by ADR-0020: the 300 companies of `data/universe/d25/added.csv` join the 50 in MS3 (350, keyed by CIK). Extraction `ext_doc_v1_d25` by company claims (75 each for juyuanjuyuan, longtimenos, ewu18, paranxia919; emilyyyliuu the 50's not-yet-extracted filings), $40 per added company. Path to the M3-04 training set: ingest and audit of the 350, `process` part 2 (ADR-0019) and a new processed run, extraction, one resolve run. M3-01, M3-02 and M3-04 current state synced; M3-02.4 replaced in place. 2026-11-04: `ext_doc_v1_d25` done for the 298 companies of `proc_20261030_r2`; 52 were held (STATUS caveat 13), PR #97 brings 41 back: processed run, extraction `ext_doc_v1_d25b` and labels are M3-02.7 to .9 and M3-01.11 (PR #100); the other 11 wait for D7 (M3-02.10). 2026-11-21: `proc_20261120_r1` brought back 6 of them, extracted as `ext_doc_v1_d25c` (M3-02.10, PR #201); 2026-11-23: `proc_20261122_r1` (ADR-0046) brought back the last 5, extracted as `ext_doc_v1_d25d` (M3-02.10, PR #204) |

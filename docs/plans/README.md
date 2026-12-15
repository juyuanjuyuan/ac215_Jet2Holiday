# docs/plans/ — roadmap and milestone plans (plans only)

This file is the **overall plan** (the roadmap) for the course milestones MS2-MS5. The detailed plans are the files in `milestone2/` ... `milestone5/`.
This folder holds plans only: what the team intends to do. What people did is recorded in the work log, `docs/worklog/<handle>/MMDD.md` (one directory per person, one file per day).
**The roadmap and the detailed plans are one document set: when you change one, you change the other in the same PR** (AGENTS.md section 9, summarized in section 9 below).

Written 2026-10-08 from the four course pages (https://harvard-iacs.github.io/2026-AC215/milestone2/ ... `milestone5/`), `docs/requirements/` and the repo state of that day.
Implementation plans remain **proposals for the team to audit**. The learning scope is decided in [ADR-0005](../decisions/ADR-0005-single-outcome-task.md): outcome prediction is the only learned task; extraction uses pretrained LLM few-shot inference at document level with LLM-drafted, human-reviewed examples and a verifier call ([ADR-0006](../decisions/ADR-0006-document-context-extraction-rules.md)); nobody verifies its output ([ADR-0010](../decisions/ADR-0010-human-verification-of-llm-extraction.md) rejected 2026-10-17), so it is reported with automated checks only. MS2 course wording was checked on 2026-10-09; D1 tracks whether prompt adaptation satisfies its baseline requirement.

**Project goals (updated 2026-10-15, [ADR-0008](../decisions/ADR-0008-explanation-and-recommendation-goals.md), accepted 2026-11-12).**

1. **Core (unchanged).** The trained outcome predictor returns a numerical outcome, a conformal interval and the implied probability that the claim holds (M3-04, M4-01, M4-02).
2. **Standard goal (added; part of the final deliverable).** For every probability the app shows, a pretrained LLM writes a short explanation. It works from retrieval over point-in-time filings, the label store and the predictor's attributions, cites its sources, and never changes the number (M4-10, done with MS4; D19 decided 2026-11-30, ADR-0049).
3. **Ultimate goal (stretch; not required by 2026-12-15).** An LLM is fine-tuned to turn the probability, the company's stock data up to `t0` and macro data published by `t0` (raw acquisition is separately approved under D21; feature policy decided by D23, ADR-0038) into an investment recommendation. Its labels are the company's and the market's returns after the target period (M5-09; D20 decided (a), ADR-0037; no fine-tuning for now, D22, ADR-0040; raw acquisition has its own D21 approval).

Goal 3 and AGENTS.md section 5 ("not investment advice") are reconciled by D20 (a), ADR-0037: the output of goal 3 is a research statistic, never shown as advice.

## 1. Two kinds of plan, and where the record of work lives

| Kind | Where | Written | Purpose | Status words |
|---|---|---|---|---|
| Roadmap (this file) | `docs/plans/README.md` | by the team, kept current | milestone order, dates, dependencies, decision register, scope tiers | per-row status below |
| Milestone plan | `docs/plans/milestoneN/NN-<slug>.md` (+ `README.md` index) | before the milestone starts, then audited | what to build for one workstream, mapped to course requirements and to the architecture; tasks, acceptance, assumptions, decisions | `proposed`, `audited`, `in-progress`, `done`, `dropped` |
| Work log entry (not a plan; it lives in `docs/worklog/`) | `docs/worklog/<handle>/MMDD.md`, one `##` entry per task | before each branch/PR (AGENTS.md section 2) | the execution record of one piece of work; checked by `scripts/check_worklog.py` | `planned`, `in-progress`, `done`, `continued`, `abandoned` |

A milestone plan does **not** replace a work log entry. Work flows: roadmap row -> milestone plan task `M3-02.3` -> your entry in today's day file (cite the task id in `refs:`) -> PR.
When the entry reaches `done`, flip that task's status in the milestone plan and roll the plan's status up (section 9).
`scripts/check_worklog.py` validates the entries in `docs/worklog/` and does not look at `docs/plans/`; the plans are kept consistent by the sync rule (section 9).

## 2. Calendar (course pages, fetched 2026-10-08; the MS5 page again on 2026-12-06)

| Milestone | Due (10:00 PM ET, Canvas commit hash / portal) | Branch | Course focus | Days from 2026-10-08 |
|---|---|---|---|---|
| MS2 | Tue 2026-10-20 | `milestone2` | containers, one-command pipeline, data versioning, baseline, app skeleton | 12 |
| MS3 | Thu 2026-11-12 | `milestone3` | W&B, Vertex AI training and pipelines, Cloud Run, monitoring, working API | 35 |
| MS4 | Tue 2026-12-01 | `milestone4` | frontend, GitHub Actions CI, unit/integration/system tests (>= 50% coverage on API/backend), design document | 54 |
| MS5 | Showcase Mon 2026-12-14; due Tue 2026-12-15 (no late submissions) | `main` | Kubernetes, CI/CD deploy on merge (>= 70% coverage), ML workflow with gates, video, blog, peer review, booth | 68 |

Each of MS2-MS4 is a 15-minute TF presentation with Q&A on the slides **and the repository**; every member must be able to answer on every part. No rubric is published for MS2-MS4: confirm it with the TF.
MS5 weights (course page of 2026-12-06): video 12 (50%), blog 7.2 (30%), repository 2.4 (10%), group flair 1.2 (5%), peer evaluation 1.2 (5%), 24 points; the showcase carries no points of its own (Best of Show is judged there).
The MS5 course page (fetched 2026-12-10) links no template repository and names no folder layout, so there is no layout to map (`docs/release/structure-20261210.md`).
The proposals' milestone dates were "TBD (course calendar)"; the table above closes that open question.

## 3. Roadmap

Plan ids are `M<milestone>-<nn>`. Owners are `TBD` until the team assigns them at the audit meeting (`docs/STATUS.md` names owners only for ingest/process: juyuan).
"Course" lists the requirement ids in the milestone index (`C2.x` ...). Status is the plan's own `status`; keep it equal to the plan file's header (section 9).

### MS2 — due 2026-10-20: "it runs from one command, and a baseline exists"

Goal: one-command no-network sample pipeline from processed data through cached few-shot extraction, XBRL scoring and the numeric outcome baselines to the app skeleton. Live calls are explicit/capped. Human examples and independent audits check preprocessing; M2-09 reports the outcome baseline without weight training. D1/TF confirms the course interpretation of adaptation.

| Plan | File | Stage | Owner | Internal due | Depends on | Course | Status |
|---|---|---|---|---|---|---|---|
| M2-01 Containerize every pipeline component and run the pipeline with one command | `milestone2/01-containers-and-compose.md` | mlops | juyuan | 2026-10-16 | M2-02 | C2.2, C2.3 | done |
| M2-02 Record the data version every container reads and writes | `milestone2/02-data-versioning.md` | mlops | longtimenos | 2026-10-13 | — | C2.4 | done |
| M2-03 A local container environment, setup documentation and a screenshot of running containers | `milestone2/03-environment-and-setup.md` | infra | juyuan | 2026-10-12 | — | C2.1 | done |
| M2-04 Extraction guideline and reviewed few-shot examples | `milestone2/04-extraction-examples-and-audit.md` | annotate | longtimenos | 2026-10-14 | — | C2.5 | done |
| M2-05 LLM few-shot extraction and preprocessing quality | `milestone2/05-llm-few-shot-extraction.md` | extract | longtimenos | 2026-10-16 | M2-04 | C2.5 | done |
| M2-06 Resolver v0 - check revenue guidance against first-reported XBRL | `milestone2/06-resolver-v0-revenue.md` | resolve | paranxia919 | 2026-10-16 | M2-05 | C2.5 | done |
| M2-07 Wireframes and a minimal working app (API plus static UI) over the sample data | `milestone2/07-app-skeleton.md` | api/web | emilyyyliuu | 2026-10-16 | M2-06, M2-09 | C2.6 | done |
| M2-08 MS2 submission, evidence pack, slides and Q&A preparation | `milestone2/08-delivery-and-presentation.md` | docs | TBD | 2026-10-19 | M2-01, M2-02, M2-03, M2-05, M2-07, M2-09 | C2.7, C2.8 | proposed |
| M2-09 Outcome prediction baselines - numeric baselines on development, a pretrained LLM on the held-out test | `milestone2/09-outcome-llm-baseline.md` | predict | ewu18 | 2026-10-16 | M2-05, M2-06 | C2.5 | done |
### MS3 — due 2026-11-12: "a working backend"

Goal: versioned LLM few-shot batch extraction; resolver v1 and XBRL numerical label store; trained outcome predictor with uncertainty compared with the ordinary LLM baseline; tracked Vertex outcome training/pipeline; prediction API on Cloud Run with logs/tests. No trained extractor.

| Plan | File | Stage | Owner | Internal due | Depends on | Course | Status |
|---|---|---|---|---|---|---|---|
| M3-01 Resolver v1 - tiers, claim lineage, withdrawn detection, label store and splits | `milestone3/01-resolver-v1-and-label-store.md` | resolve | ewu18 | 2026-11-03 | M2-06, M3-02 | (project) | done |
| M3-02 LLM few-shot batch extraction and quality control | `milestone3/02-llm-batch-extraction.md` | extract | paranxia919 | 2026-11-02 | M2-04, M2-05 | (project) | done |
| M3-03 Outcome training, experiment tracking and Vertex pipeline | `milestone3/03-vertex-pipeline-and-tracking.md` | mlops | emilyyyliuu | 2026-11-06 | M2-01, M2-02, M2-03, M3-01, M3-04 | C3.1, C3.2, C3.3, C3.5 | done |
| M3-04 Outcome predictor v0 with numerical targets and conformal intervals | `milestone3/04-predictor-v0-conformal.md` | predict | longtimenos | 2026-11-05 | M3-01, M2-09 | C3.1, C3.2, C3.7 | done |
| M3-05 Prediction API v1 on Cloud Run with Cloud Logging, tests and documented redeploy | `milestone3/05-api-cloud-run-monitoring.md` | api/mlops | juyuanjuyuan | 2026-11-11 | M2-07, M3-04 | C3.4, C3.6, C3.7 | done |
| M3-06 MS3 README, evidence, submission and TF presentation | `milestone3/06-delivery-and-presentation.md` | docs | paranxia919 | 2026-11-11 | M3-01, M3-02, M3-03, M3-04, M3-05 | C3.8, C3.9, C3.10 | done |
### MS4 — due 2026-12-01: "an application, tested, deployment-ready"

Goal: React frontend with the five screens; API v2 with a frozen contract; GitHub Actions CI with tests and >= 50% coverage on API/backend; the application design document; outcome predictor experiments, feature/calibration ablations and pipeline freeze; the one-time held-out evaluation; selection correction; trading test per decision D12; an LLM + RAG explanation of every probability the app shows (standard goal, M4-10).

| Plan | File | Stage | Owner | Internal due | Depends on | Course | Status |
|---|---|---|---|---|---|---|---|
| M4-01 Outcome predictor experiments, ablations and candidate freeze | `milestone4/01-outcome-experiments-and-ablations.md` | predict | ewu18 | 2026-11-23 | M3-01, M3-03, M3-04, M4-14 | (project) | done |
| M4-02 Held-out outcome evaluation with frozen pipeline versions | `milestone4/02-heldout-evaluation.md` | eval | juyuanjuyuan | 2026-11-25 | M4-01, M3-04, M3-01 | (project) | done |
| M4-03 Selection-bias correction - resolvability ladder, inverse probability weighting and assumption-free bounds | `milestone4/03-selection-correction.md` | selection | emilyyyliuu | 2026-11-27 | M3-01, M3-02, M4-12, M4-13 | (project) | in-progress |
| M4-04 Trading-strategy test - does the predicted probability add information beyond prices (go / no-go) | `milestone4/04-trading-backtest.md` | eval | juyuanjuyuan | 2026-11-28 | M4-02, M4-15 | (project) | done |
| M4-05 API v2 - the data every screen needs, a frozen contract and contract tests | `milestone4/05-api-v2-and-contract.md` | api | ewu18 | 2026-11-24 | M3-05, M3-04, M4-10, M4-11, M4-12, M4-13 | C4.2 | done |
| M4-06 React frontend with the five screens, usable states and its own tests | `milestone4/06-frontend.md` | web | emilyyyliuu | 2026-11-26 | M4-05 | C4.2 | in-progress |
| M4-07 GitHub Actions CI (build, lint, test, coverage) and the automated test suite with its documentation | `milestone4/07-ci-and-testing.md` | mlops | juyuanjuyuan | 2026-11-27 | M2-01 | C4.3, C4.4, C4.5 | done |
| M4-08 Application design document (the seven parts the course asks for), verified against the code | `milestone4/08-design-document.md` | docs | ewu18 | 2026-11-28 | M4-05, M4-06 | C4.1 | done |
| M4-09 MS4 deployment-readiness check, README, submission and TF presentation | `milestone4/09-delivery-and-presentation.md` | docs | team | 2026-11-30 | M4-05, M4-06, M4-07, M4-08 | C4.6, C4.7 | in-progress |
| M4-10 Explain each predicted probability with a retrieval-augmented LLM, grounded in point-in-time sources and cited | `milestone4/10-probability-explanation-rag.md` | predict | paranxia919 | 2026-11-23 | M3-01, M3-02, M3-04 | C4.2 | done |
| M4-11 Dynamic probability - update each open claim's probability as new point-in-time information arrives | `milestone4/11-dynamic-probability.md` | predict | longtimenos | 2026-11-23 | M3-01, M3-04 | C4.2 | done |
| M4-12 Non-GAAP claims verified from the company's own earnings release (ADR-0032 steps 1-2) | `milestone4/12-nongaap-company-release.md` | resolve | paranxia919 | 2026-11-23 | M3-01, M3-02 | (project) | done |
| M4-13 Non-numeric claims verified from later SEC filing text, then public web sources (ADR-0032 steps 3-4) | `milestone4/13-non-numeric-claims.md` | resolve | longtimenos | 2026-11-26 | M3-01, M3-02 | (project) | done |
| M4-14 Capex as the third scored family, and the bundled processed run it needs | `milestone4/14-capex-and-processed-run.md` | resolve | ewu18 | 2026-11-20 | M3-01 | (project) | done |
| M4-15 Outcome predictor for every scored metric family (gross margin, capex, non-GAAP, non-numeric, directional) | `milestone4/15-multi-family-predictor.md` | predict | longtimenos | 2026-11-27 | M4-11, M4-12, M4-13, M4-14 | (project) | done |
### MS5 — showcase 2026-12-14, due 2026-12-15: "deployed, automated, shown"

Goal: GKE deployment with a scaling demo; CI/CD that deploys on merge with >= 70% coverage; retraining and promotion gated by thresholds; incremental ingest and rescoring with Q3-2026 claims; final evaluation; booth with public URL and QR code; 6-minute video, blog, peer review. Ultimate goal (stretch, may continue after the course): M5-09.

| Plan | File | Stage | Owner | Internal due | Depends on | Course | Status |
|---|---|---|---|---|---|---|---|
| M5-01 Deploy the application on GKE, document the commands, and demonstrate manual scaling | `milestone5/01-gke-deployment-and-scaling.md` | mlops | juyuanjuyuan | 2026-12-09 | M4-07, M4-09 | C5.1 | in-progress |
| M5-02 CI/CD - tests on every container and PR, 70% coverage, deploy to GKE on merge to main | `milestone5/02-cicd-and-coverage.md` | mlops | ewu18 | 2026-12-09 | M4-07, M5-01 | C5.2 | done |
| M5-03 ML workflow - automated retraining and a promotion gate so only qualifying models deploy | `milestone5/03-ml-workflow-retrain-and-gates.md` | mlops | longtimenos | 2026-12-09 | M3-03, M5-02, M5-04 | C5.3 | done |
| M5-04 Incremental ingest of new filings, a new processed run, extraction of new filings only, resolution and rescoring | `milestone5/04-incremental-ingest-and-rescoring.md` | ingest/process | longtimenos | 2026-12-08 | M3-01, M3-02, M3-03 | C5.3 | done |
| M5-05 Final evaluation on the prospective set, and the final report that every other deliverable quotes | `milestone5/05-final-evaluation-and-report.md` | eval | longtimenos | 2026-12-09 | M4-02, M4-03, M5-04 | (project) | in-progress |
| M5-06 Showcase booth - public URL, QR code, demo script, fallbacks and rehearsals | `milestone5/06-showcase.md` | web/mlops | emilyyyliuu | 2026-12-13 | M5-01, M5-05 | C5.8, C5.9 | in-progress |
| M5-07 Six-minute video, 600-800 word blog post, self and peer review forms, and the submission package | `milestone5/07-video-blog-peer-review.md` | docs | paranxia919 (video), ewu18 (blog) | 2026-12-13 | M5-05, M5-06 | C5.5, C5.6, C5.7 | in-progress |
| M5-08 Release gate, final README, repository hygiene and teardown plan | `milestone5/08-release-gate-and-final-repo.md` | docs | longtimenos | 2026-12-12 | M5-01, M5-02, M5-03, M5-04, M5-05, M5-06, M5-07 | C5.4 | in-progress |
| M5-09 Ultimate goal (stretch) - an LLM fine-tuned to turn the predicted probability, point-in-time stock data and macro data into an investment recommendation | `milestone5/09-investment-recommendation-llm-stretch.md` | predict | TBD | 2026-12-13 | M3-04, M4-02 | (project) | proposed |
## 4. Critical path and dependencies

```mermaid
flowchart LR
  M204["M2-04 guideline + reviewed prompt examples"] --> M205["M2-05 few-shot extraction"]
  M205 --> M206["M2-06 XBRL resolver v0"]
  M205 --> M209["M2-09 outcome baselines (numeric on dev, LLM on test)"]
  M206 --> M209
  M206 --> M207["M2-07 app skeleton: prediction vs actual"]
  M209 --> M207
  M205 --> M302["M3-02 batch extraction"]
  M206 --> M301["M3-01 numerical label store + splits"]
  M302 --> M301
  M301 --> M304["M3-04 trained outcome predictor"]
  M209 --> M304
  M201["M2-01 containers"] --> M303["M3-03 Vertex outcome pipeline"]
  M202["M2-02 data versions"] --> M303
  M304 --> M303
  M304 --> M401["M4-01 outcome experiments + freeze"]
  M303 --> M401
  M401 --> M402["M4-02 held-out evaluation once"]
  M402 --> M403["M4-03 selection analysis"]
  M402 --> M404["M4-04 trading test (D12 go)"]
  M303 --> M503["M5-03 outcome retrain + gates"]
  M207 --> M305["M3-05 API on Cloud Run"]
  M305 --> M405["M4-05 API v2"] --> M406["M4-06 frontend"]
  M405 --> M407["M4-07 CI + tests"] --> M501["M5-01 GKE"] --> M502["M5-02 CI/CD"]
  M504["M5-04 incremental inference + resolution"] --> M505["M5-05 prospective evaluation"]
  M402 --> M505
  M501 --> M506["M5-06 booth"]
  M304 --> M410["M4-10 LLM + RAG explanation (standard goal)"]
  M301 --> M410
  M410 --> M405
  M304 --> M411["M4-11 dynamic probability"]
  M301 --> M411
  M411 --> M401
  M411 --> M405
  M301 --> M412["M4-12 non-GAAP verdicts (company release)"]
  M301 --> M413["M4-13 non-numeric verdicts (SEC text, web)"]
  M301 --> M414["M4-14 capex verdicts + bundled processed run"]
  M414 --> M401
  M412 --> M403
  M413 --> M403
  M412 --> M405
  M413 --> M405
  M411 --> M415["M4-15 predictor for every scored family"]
  M412 --> M415
  M413 --> M415
  M414 --> M415
  M415 --> M404
  M402 -.-> M509["M5-09 recommendation LLM (ultimate goal, stretch)"]
```

Critical path: validate prompt examples/schema -> extract structured claims -> resolve actual XBRL outcomes -> build chronological training/calibration data -> train/compare outcome predictors -> freeze pipeline -> final evaluation. The MS2 ordinary-LLM baseline uses the same outcome task but no weight fitting. Inference costs are separately capped under D5; outcome training uses the approved D10 compute budget.
Start now: D5 model/release-date and API caps, and a development sample that can be resolved. Complete label-schema/split work on resolver v0 while batch extraction continues. D6/D7 and the MS3 CPU-training/cloud budget remain due 2026-10-27.
The standard goal (M4-10) runs beside the predictor. Its retrieval index and point-in-time filter can start in MS3 from `processed/` and the label store. The generator needs the predictor's artifact (M3-04), and the explanation schema must be fixed before the API v2 freeze on 2026-11-17. M5-09 is off the critical path.

## 5. Scope tiers (what to cut first)

The course imposes infrastructure, baseline/training evidence and delivery requirements. The TF confirmed on 2026-10-18 that rule-based baselines on development plus the LLM baseline on the held-out test meet the MS2 baseline requirement (D1, ADR-0014); extraction quality is reported with automated checks only, because nobody verifies the extraction output (ADR-0010 rejected).

| Milestone | Course minimum / required evidence | Project data/model work | Stretch |
|---|---|---|---|
| MS2 | M2-01/02/03/07/08; C2.5 baseline scripts and logs via M2-09 (confirmed by the TF, ADR-0014; no M2-09.6 fitting) | M2-04 reviewed examples; M2-05 inference extraction; M2-06 actual outcome labels; M2-09 numeric outcome baselines on development (LLM baseline frozen, scored in M4-02) | mock-up polish |
| MS3 | M3-03 tracked outcome training/pipeline and C3.3 applicability; M3-04 trained model/API artifact; M3-05/06; M3-01 split/schema | M3-02 batch inference/quality; richer resolver audit/tiers; conformal and development evaluation | extra prompt comparisons or calibration variants |
| MS4 | M4-05/06/07/08/09 | M4-01 outcome experiments/freeze; M4-02 final evaluation; M4-03 selection analysis; M4-10 explanation of every served probability (standard goal; template fallback if the LLM path is late) | M4-04 trading test; additional outcome experiments; M4-10.8 on-request explanations |
| MS5 | M5-01/02/03/06/07/08; outcome retrain/promotion evidence | M5-04 versioned incremental extraction/resolution; M5-05 prospective report; explanations for rescored claims (M4-10.7) | HPA (M5-01.7, cut 2026-12-11), canary rollout; M5-09 ultimate goal (cut first; may continue after the course) |

The learning task is numerical outcome prediction. The standard goal adds no learned weights. The ultimate goal (M5-09) adds no learned weights for now (D22, ADR-0040: no fine-tuning). People review the LLM-drafted extraction examples (ADR-0006); nobody verifies the extraction output (ADR-0010 rejected); LLM extraction outputs supply structured inputs; later XBRL actuals supply training and evaluation labels.

## 6. Starting state (as of 2026-10-08)

| Thing | State | Source |
|---|---|---|
| Universe | 50 companies, CIK-keyed | `data/universe/` |
| `raw/` | 4,192 objects, fetcher `edgar-v0.3`, audited 2026-09-29; latest filing t0 2026-09-24 | `docs/STATUS.md` |
| `processed/proc_20261002_r2` | current; 34 gates, 68 tests passed on the owner's machine | `docs/STATUS.md` |
| Sentences | 1,673,158; candidate-FLS 145,546 (`pre_tier` 0/1/2/3 = 127,662 / 13,602 / 2,072 / 2,210) | measured 2026-10-08 on the local copy of r2 |
| Tier-3 revenue-growth sentences | 1,065 (879 with t0 < 2025, 186 from 2025 including 2026 live ones); in 242 of 505 company-years; median 3 per company-year. Sentences, not de-duplicated claims | same |
| Tier-3 gross-margin sentences | 41 in 16 company-years (tiers 2+3: 80 in total) | same |
| Seed set | 500 candidates in `gs://claimledger/annotations/seed_v0/`, labels empty, drawn only from rule-flagged candidates, equal quota per (form, section, metric, tier) | `src/process/seed.py` |
| Containers | `src/process/Dockerfile` exists, never built; none for ingest; Docker not installed on the owner's machine | `src/process/README.md` |
| CI | `worklog-check` only | `.github/workflows/` |
| Data versioning | run ids + manifests; DVC not configured | `docs/STATUS.md` |
| Code for extract / resolve / predict / api / frontend | none | `src/` |
| Teammate access to the bucket | per Google account, granted by the bucket owner | `AGENTS.md` section 3 |

Reading of the numbers: the held-out period (claims from 2025) has on the order of 100-190 tier-3 revenue sentences, so only large effects are detectable (the detailed proposal says the same). Gross margin has too few tier-3 sentences to be a second primary family on its own: see D6.

## 7. Decision register

These are "ask first" items (AGENTS.md section 6) or choices where the two proposals disagree (`docs/requirements/README.md`). The **default** is what the plans assume if nobody objects by the date; it is a suggestion, not a decision.
Record every decided item as an ADR in `docs/decisions/` (copy `docs/decisions/TEMPLATE.md`) and put the ADR number in the "Decided" column in the same PR.

| ID | Question | Options | Suggested default | Decide by | Blocks | Decided |
|---|---|---|---|---|---|---|
| D1 | MS2 track and meaning of baseline adaptation | non-RAG prediction workflow; LLM/RAG course route; TF-approved exception | Ask TF whether scripted ordinary LLM + structured claims / few-shot adaptation meets C2.5. If fitting required, use M2-09.6 outcome regression | 2026-10-10 | M2-05, M2-08, M2-09 | decided 2026-10-18: TF confirmed rule-based baselines on development plus the LLM baseline on the held-out test meet C2.5; no fitting (ADR-0014); scope ADR-0005 |
| D2 | Data versioning | (a) run ids + manifests + `data_versions.yaml` only; (b) (a) plus DVC pointer files; (c) full DVC with remote | (a) | 2026-10-10 | M2-01, M2-02 | ADR-0002 |
| D3 | How the one-command run gets input without credentials | A: raw sample -> process (needs process changes); B: start from a processed sample, process container runs only in `full` profile | B | 2026-10-10 | M2-01 | ADR-0002 |
| D4 | Experiment tracker | W&B (team proposal, named by the course) vs another | W&B | 2026-10-27 | M3-03 | decided 2026-11-08 (team): W&B, ADR-0026 |
| D5 | LLM provider/model/release dates and separate extraction/outcome inference caps | hosted vs local pretrained model; zero/few-shot settings | approved small pilots, then separately capped inference batches | 2026-10-12 / 2026-10-27 | M2-05, M2-09, M3-02, M3-04, M4-02, M5-04 | scope ADR-0005; extraction (ADR-0017 A1-A4, accepted 2026-10-27): the team's Claude school accounts through the existing CLI runner, split by company claims like the `ext_doc_v1` shards (each claimant extracts their companies under their own Google and Claude accounts, monitored by their own agent; only extraction is claimed, one operator runs ingest, audit, `process` and resolve for all companies; A1 revised 2026-10-28), the frozen `ext_doc_v1` configuration under a new run id; caps at list price of $40 per added company (ADR-0020, 2026-10-29) and $40 per quarter for new filings of existing companies; a runner or model change (Vertex AI later) is a new run id, compared first on the same sample; a re-extraction of every company is approved separately; outcome baseline: gpt-oss-120b (gpt-oss-20b withdrawn, ADR-0015), eligibility by documented pretraining cutoff without a knowledge probe (ADR-0013); gpt-oss-120b on Vertex AI in the team project, cap $10 for the ADR-0015 run (juyuanjuyuan, 2026-10-19), scored on the held-out test early (ADR-0015); MS4: USD 100 in total for LLM API calls billed to the team project, each run logging model, tokens and cost (team, 2026-11-12, ADR-0039) |
| D6 | Second metric family | gross margin from the current `processed/` (tier 3 on magnitude, tiers 2-3 on direction) vs capex (needs a new `processed/` column) vs direction-only gross margin | gross margin now, capex with the next processed run (count study M3-01.10) | 2026-10-27 | M3-01, M4-14 | decided 2026-11-12 (team): gross margin second (built in M3-01.4), capex third (M4-14); basis `GAAP` or `unclear`; ADR-0029 |
| D7 | Revenue-concept rule (`docs/STATUS.md` open decision 1) | keep literal rule; CHTR-only override; priority-guard | priority guard (R2: 151/151 adjudicated, changes only the 8 CHTR periods in r2) | 2026-10-27 | M4-14 (moved from M3-01.1), any new `processed/` run id | decided 2026-11-12 (`src/process` owner): R2 guard 0.9 over the priority concepts; ADR-0030 (accepted on the owner's PR approval) |
| D8 | Outcome predictor architecture | quantile GBM/linear; separately specified numerical outcome LLM fine-tune | structured quantile models first; freeze target/features/evaluation and compute requirements in M3-04.1 | 2026-10-27 | M3-03, M3-04, M4-01 | decided 2026-11-11 (team): ADR-0028, quantile LightGBM on the surprise against the guidance midpoint with split-conformal intervals per claim kind |
| D9 | Share the six `AUDIT_FILES` (privacy of the SEC User-Agent contact) | share after redaction; keep local | owner approved sharing the selected 58-file whitelist as-is in this private repository; future scripts must read the contact from the environment | 2026-10-08 | M2-01 (sample run and CI), M2-03 | ADR-0001 |
| D10 | Cloud training/deployment budget | CPU outcome Vertex jobs, Cloud Run, later GKE; new compute only if separately approved | approve each line item/cap for the selected architecture. API calls are separately capped under D5 | Vertex 2026-10-27; GKE 2026-11-17 | M3-03, M3-04, M3-05, M4-01, M5-01, M5-03 | ADR-0002 (MS2 cloud part); scope ADR-0005. Cloud Run line item decided 2026-11-06 by juyuanjuyuan (M3-05 owner): USD 10 until the end of the course for the service `claimledger-api` and its Artifact Registry images (min 0 / max 2 instances, expected about USD 0 a month); above it, scale down or stop the service and ask. Vertex line item decided 2026-11-08 (team, ADR-0026): CPU only (`n1-standard-4`/`e2-standard-4`, `us-central1`), USD 10 for all M3-03 jobs and pipeline runs in MS3, 30-minute job limit, each submission confirmed by the M3-03 owner. MS4 outcome experiments (team, 2026-11-12, ADR-0039): USD 10 for cloud training jobs and pipeline runs in MS4, CPU only, 30-minute job limit. GKE line (team, 2026-11-12, ADR-0039): approved when M5-01 needs it, with a total cap set then, the smallest configuration, shutdown after the showcase and a named owner. GKE line item set 2026-12-08 by juyuanjuyuan (M5-01 owner): USD 50 in total for the Autopilot cluster `claimledger`, its load balancer and static IP; one replica per Deployment outside the scaling demonstration and the showcase; teardown after the course grades are final, earlier if the spend nears the cap (set 2026-12-14), by juyuanjuyuan (`docs/deployment.md` section 2) |
| D11 | Serving stack and auth | Cloud Run (MS3) then GKE (MS5), vs GKE only; public vs IAM-protected API | Cloud Run then GKE (the course sequence); public read-only API; confirm with the TF | 2026-10-27 | M3-05, M5-01 | decided for MS3 2026-11-07: ADR-0024. The TF (Peter): "Public access should be fine for MS3." The Cloud Run service stays public, unauthenticated and read-only (no change to the live service). Serving stack: Cloud Run in MS3 (deployed), GKE in MS5 (required by the course, C5.1). Public read-only stays the default for MS4 and the MS5 GKE deployment and showcase; it is re-confirmed with the TF at the MS5 audit (2026-11-17) |
| D12 | Trading-strategy test | core (detailed proposal) vs extension goal (team proposal); needs prices and Fama-French factors = a new data source | go/no-go on 2026-11-17 after M4-02 is frozen; default no-go if M4-01/02 are late | 2026-11-17 | M4-04 | ADR-0031 (team, 2026-11-12): **go**; owner juyuanjuyuan; price source still ask-first (M4-04.2) |
| D13 | How claims whose outcomes arrive after the M4-02 cut-off (mostly Q3-2026 targets guided in 2026) are reported | added to the held-out test vs a separate "prospective" set next to the 2025+ held-out test | separate prospective set (defined once in M5-04.7); never mixed into the M4-02 held-out score | 2026-11-17 | M4-02, M5-05 | decided 2026-11-12 (team): separate prospective set, never merged into the M4-02 held-out score; ADR-0036 |
| D14 | Re-ingest of earnings 8-Ks missed by the Item 2.02 rule (`docs/STATUS.md` caveat 2) | backfill the 7+ known misses; accept the gap and document | document the gap in MS2-MS4; decide the backfill before the first incremental ingest | 2026-11-10 | M5-04 | decided 2026-10-25 (team): backfill, and every `edgar-v0.4` run keeps non-2.02 8-Ks whose release title is an earnings release or a guidance update (ADR-0018) |
| D15 | Where new code lives | `src/selection/`, `src/backtest/`, `src/frontend/`, `deploy/`, `docs/evidence/` | as listed; same shape as `src/process/` | 2026-10-10 | all code plans | |
| D16 | Align proposal wording and the roadmap | universe wording, "Jev" token, MS contents, dates | the team edits `docs/requirements/` by agreement; plans follow `docs/plans/` until then | 2026-10-20 | none | |
| D17 | GCS prefixes for derived layers (label store, extractions, models and pointers, predictions, serving snapshot) | new top-level prefixes (`labels/`, `extractions/`, `models/`, `serving/`), each create-only and code-generated; one `derived/` prefix; inside `processed/` | separate top-level prefixes; changes the GCS layout in AGENTS.md and `docs/architecture.md` through an ADR | 2026-10-27 | M3-01, M3-02, M3-03, M3-04, M3-05, M4-01, M5-03 | ADR-0017 C2 (accepted 2026-10-27): separate top-level prefixes, as used now (`extractions/`, `labels/`; later `models/`, `serving/`), each create-only and code-generated; create-only writes by the pipeline are approved in advance (C1) |
| D19 | Explanation stack for the standard goal (ADR-0008): generator, embeddings, index, call cap, on-request generation | hosted pretrained LLM vs open-weights model in our project; hosted vs local embeddings; in-process index vs Vertex AI Vector Search; precomputed only vs precomputed + capped on-request | pretrained model with a known release date and its own call cap (set the D5 way); local embeddings and an in-process index rebuilt from versioned inputs; precomputed explanations, on-request only for user-entered claims with a template fallback; no fine-tuning | 2026-11-10 | M4-10, M4-05, M4-06 | decided 2026-11-30 (ADR-0049, M4-10 owner; deferred by the team 2026-11-12): BM25 in process, occlusion drivers on B2p, the cascade `claude-sonnet-5-5` then `claude-opus-5-5` picked by a pre-written bake-off rule, precomputed only (M4-10.8 cut) |
| D20 | Ultimate goal: may the project present a model investment recommendation? AGENTS.md section 5 and the team proposal say "not investment advice" | (a) research-only signal reported as statistics, never shown as advice; (b) labelled app output after an AGENTS.md section 5 change in its own PR; (c) drop M5-09 | (a); (b) only by team agreement, after asking the course staff | 2026-11-17 | M5-09 | decided 2026-11-12 (team): (a), research statistics only, never shown as advice; ADR-0037 |
| D21 | First-tier macro acquisition for outcome predictors and M5-09 | owner-selected original providers for 22 indicators; remaining 5 deferred; no FRED acquisition | original source histories + available revision evidence, create-only raw; D23 decides features later | approved 2026-10-15 | M3-04, M5-09 | ADR-0009; original-source approval; [M5-09.2 / work log](../worklog/juyuanjuyuan/1015.md), [PR #37](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/pull/37) |
| D22 | Fine-tuning the M5-09 recommendation LLM: base model, where it runs, compute, licence of CRSP-derived rows | LoRA on an open-weights model in our GCP project; a hosted fine-tuning API (sends CRSP-derived rows to a third party); prompted baseline only | open weights + LoRA in our project, only after development-fold baselines and a separate D10 budget line; weights not published | 2026-11-24 (go/no-go before the course ends) | M5-09 | decided 2026-11-12 (team): no fine-tuning for now; M5-09 runs its development-fold baselines, including a zero-shot LLM; ADR-0040 |
| D23 | How revised macro data becomes predictor columns | latest revision already released at prediction time; first-release comparison; separately declared dynamic prediction time | **TBD**; team values revised macro state for target achievement; release-date alignment remains required, no later revisions backfilled to t0 | before macro feature construction/training | M3-04, M5-09 | decided 2026-11-12 (team): the latest vintage available at t0, no later revision backfilled; the Philadelphia Fed Real-Time Data Set for Macroeconomists (the 9 series of `src/predict/features.py`) approved as a source; ADR-0038 (deferred by the owner 2026-10-15, ADR-0009) |
| D24 | Which stages need model baselines | all four of the original AGENTS.md list; zero-shot extraction prompt only; predictor baselines only | predictor only: base rate per family, M2-09 zero-shot LLM outcome prediction, structured-feature predictor; the extractor has none (and no human verification: ADR-0010 rejected 2026-10-17) | decided 2026-10-15 | M2-05, M2-09, M3-04, M4-01 | ADR-0011 (accepted 2026-11-12) |
| D25 | Expand the company set beyond the 50 largest Nasdaq companies of 2015 | keep the current universe; add smaller or more volatile companies (selection rule, date and size to be fixed in advance, keyed by CIK, delisted companies kept) | proposal (team, 2026-10-19): add companies in MS3, because almost all guidance in the current set is met (88.8 % of development claims, 168 of 174 held-out claims), which leaves few misses to learn from or evaluate on. Changing the universe is an AGENTS.md section 5 invariant and a section 6.1 scope change: needs a team decision, an ADR and the AGENTS.md edit before any ingest | 2026-10-27 | ingest, process, extract, resolve, M3-04, M4-02 (held-out set and the ADR-0015 rerun) | decided 2026-10-29 (team): ADR-0020. The 300 of `data/universe/d25/added.csv` (rule and draw by longtimenos, PR #77: as of 2015-12-31, US common stock on NYSE/Nasdaq/NYSE American >= USD 100M, FF12 places by market cap, a simple random sample within each industry, exact inclusion probabilities) are added to the 50; ingest reads `data/universe/universe_ingest_all.csv` (350). Treated as the 50 are (same split, purge and held-out use; the ADR-0015 baseline scored on them in M4-02). Results in three columns: the 50, the 300 weighted by `inclusion_prob`, the 350 unweighted for reference; the ADR-0015 numbers stay labelled as the 50-company run. In MS3. Extraction run `ext_doc_v1_d25`: 75 companies each for juyuanjuyuan, longtimenos, ewu18, paranxia919 (`data/extraction/claims_d25.csv`), emilyyyliuu the not-yet-extracted filings of the 50; USD 40 per added company. AGENTS.md section 5 and 6.3 changed in the same PR |
| D26 | Verify claims beyond GAAP/XBRL revenue: non-GAAP numeric, non-GAAP direction-only and GAAP non-numeric claims, with sources beyond XBRL | keep XBRL only; add the company's SEC filings; add web sources too | verify every claim a documented method can verify; sources in order XBRL, company SEC filings, web | 2026-11-12 | resolve (M3-01, resolver v1; M4-12 steps 1-2, M4-13 steps 3-4), M4-01, M4-03, API reporting (M4-05) | decided 2026-11-12 (team): ADR-0032. Every verdict carries `verdict_source` and evidence; rates per source; web absence of evidence is `indeterminate`; before use: a method spec (its review dropped 2026-11-12, ADR-0032 amendment), versioned runs, a new label run; held-out and point-in-time rules unchanged; no licensing rule (AGENTS.md since PR #145; ADR-0032 amendment). AGENTS.md sections 1, 5 and 6.1 changed in the same PR |
| D27 | Benchmark the outcome predictor against the analysts' consensus (I/B/E/S, licensed) | keep the required baselines only; the consensus as a research benchmark, comparison fixed in advance, final test on the prospective set; plus consensus features in the served model | benchmark; I/B/E/S and CRSP features may feed the served model, which shows only its probability (licensed data stay in the private bucket and members' machines, never in git, images, the API or the frontend); the prospective-set headline is against the stronger consensus-only model B1, with B0 also reported | before the M4-01 freeze (2026-11-23) | M4-01, M4-02, M4-11, M5-05 | decided 2026-11-23 (longtimenos, after asking the team): ADR-0041 accepted; proposed 2026-11-17, revised 2026-11-18; addendum of 2026-11-24 (licensed data in the weekly cloud run, three probabilities) accepted 2026-11-27 after juyuanjuyuan's review of PR #232 |

## 8. Cross-cutting rules every plan inherits

All of `AGENTS.md` section 5 (invariants) and section 6 (ask first) apply. The ones the plans hit most often:
- Held-out test (claims issued from 2025-01-01): used once per frozen candidate, only in M4-02 and M5-05. Development uses time-ordered folds. Purge development claims whose outcome was reported on or after the first test issue date.
- `t0` is the EDGAR acceptance time; features use `xbrl.as_of`. Never `*_latest`.
- GCS: `raw/` and `annotations/` create-only; `processed/<run_id>/` only by code, new run id per publish. Every bucket write, cloud job and bulk LLM call is a **[SIDE EFFECT]** with a named approval in the work log entry.
- Skipped tests are not passes; "Dockerfile written" is not "image built" (`skills/5-verify.md`, `skills/4-service-and-deploy.md` section 4.4).
- Product wording: never a single company trust score; company x metric family x horizon next to the peer base rate, with sample size and uncertainty; not investment advice; a miss is not bad faith.
- Explanations (M4-10): the probability, interval and counts are copied by code, never regenerated. Retrieval reads only documents accepted at or before the claim's `t0` and label-store rows resolved before `t0`, and never `raw/crsp/`. Prompt and retrieval are tuned on development claims only. Explanations of claims issued from 2025 are generated after M4-02 has run.
- Ultimate goal (M5-09): it does not override AGENTS.md section 5. By D20 (a), ADR-0037, its output is a research statistic, never advice shown to users. Stock inputs stop at the last price known at `t0` ("around `t0`" means up to `t0`); macro inputs are vintages published by `t0`. Labels are returns after the target period.

## 9. The sync rule (full text: AGENTS.md section 9)

A change to the roadmap and a change to a detailed plan are one change.
1. **Detailed -> roadmap.** If you change a plan's `status`, `owner`, `internal_due`, `depends_on`, `course_reqs`, its title, or add/remove/rename a plan file, update its row in section 3 above and in `milestoneN/README.md` in the same PR.
2. **Roadmap -> detailed.** If you change a date, a scope tier, a dependency, or a decision (section 7), open every plan listed in the Blocks column or the affected row and update it (and its Audit log) in the same PR.
3. **Rollup.** A plan is `done` only when all its tasks are `done` or `cut` (with a reason). Milestone index and roadmap rows show the plan's status, never their own.
4. **Work log entries.** When an entry that cites a milestone task reaches `done`, set the task row to `done` and link the entry (`docs/worklog/<handle>/MMDD.md`) and the PR.
5. **Shared record.** Anything that changes a stage's state also updates `docs/STATUS.md` (existing rule); a decided D-item gets an ADR and its number in section 7.
6. **Keep plans current.** Describe current tasks directly; record implementation and planning changes in the work log and Git history.

## 10. Plan file format

Each milestone plan has this front matter and these sections, in this order. Keep the headings: agents and the checker look for them.

```
---
title: <one line>
plan_id: M2-01
milestone: 2
stage: <mlops | infra | annotate | extract | resolve | predict | selection | eval | api | web | docs>
status: proposed            # proposed | audited | in-progress | done | dropped
owner: TBD
reviewers: []
internal_due: 2026-10-14    # the date this plan must be finished to leave integration time
depends_on: []
course_reqs: [C2.2]
proposal_refs: []
created: YYYY-MM-DD
updated: YYYY-MM-DD
---
# <plan_id> <title>

> sync note
## Goal

## Requirement trace          (course ids and the proposal text it satisfies)

## Current state (as of <date>)

## Tasks                      (id | task | output | side effect | status)

## Acceptance                 (commands and observable results; fill actuals when done)

## Assumptions to verify      (each with the command or file that checks it)

## Decisions for the auditor  (option, default, consequence)

## Risks and fallbacks

## Audit log                  (date | auditor | follow / modify / reject | what changed)

```

Task ids are `M2-01.3`. Task status: `todo`, `doing`, `done`, `cut` (with a reason in the row).
Side-effect marks: **[SIDE EFFECT]** (bucket write, cloud job, spend, bulk API call) or none.

## 11. How to audit a plan (what each teammate does)

1. Read `Goal`, `Tasks`, `Acceptance`. Then `Assumptions to verify`: run each check; write the result in the Audit log (an assumption that fails is the most valuable thing you can report).
2. For each row in `Decisions for the auditor` choose **follow** (default), **modify** (edit the plan, say why), or **reject** (mark the task `cut` or the plan `dropped` with a reason).
3. Put your handle in `reviewers`, set `status: audited` (and `owner` if you take it), add an Audit log row.
4. Apply the sync rule (section 9): roadmap row, milestone index, any affected plan, and the decision register / ADR.
5. Open a docs-only PR. Plan maintenance needs no work log entry (AGENTS.md section 9); doing the work does.

## 12. Change log

Roadmap-level changes (AGENTS.md section 9 rule 7). Newest last.

| Date | Change | By | PR |
|---|---|---|---|
| 2026-10-15 | Project goals restated as core / standard / ultimate (ADR-0008, proposed). Added M4-10 (LLM + RAG explanation, standard goal) and M5-09 (fine-tuned recommendation LLM, stretch). Added D19-D22. M4-05 now depends on M4-10. Updated M4-06, M4-08, M5-05, M5-06, the MS2/MS4/MS5 indexes, `docs/architecture.md`, `docs/requirements/README.md`, `docs/STATUS.md` and a pointer in ADR-0005. AGENTS.md is unchanged. D18 and ADR-0006/0007 are left to open PRs #31 and #28 | juyuanjuyuan (owner request, agent session) | [PR #34](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/pull/34) |
| 2026-10-15 | D21 scope/bucket approval for 27 first-tier macro indicators recorded in ADR-0009; outcome predictors included, source clearance pending after FRED terms review. D23 defers revised-value feature policy. M3-04/M5-09 and indexes synchronized; release dates, rather than observation months, govern alignment. No data fetched or model trained | juyuanjuyuan (owner request, Codex) | [PR #37](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/pull/37) |
| 2026-10-15 | D21 updated after owner explicitly approved the 22-indicator original-provider table; other 5 first-tier series deferred. M5-09.2 scoped to this acquisition and linked to completion evidence; M3-04/M5-09 indexes synchronized. D23 remains deferred; no feature/training policy chosen | juyuanjuyuan (owner request, Codex) | [PR #37](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/pull/37) |
| 2026-10-15 | Extraction wording aligned with the team decision of 2026-10-14 and the running `ext_doc_v1`: document-level input, LLM-drafted and human-reviewed examples (ADR-0006 accepted), a verifier call, and human verification of the run output instead of independent audit sets (ADR-0010, proposed). M2-04 and M2-05 task text replaced in place; headers, index rows and roadmap rows unchanged | ewu18 (team decision, agent session) | PR (this branch, `ewu18/extract-align-docs-ext-doc-v1`) |
| 2026-10-15 | Baselines are required for the outcome predictor only (ADR-0011, proposed): AGENTS.md section 5 rewritten, M2-05.3 cut, the zero-shot extraction variant removed, D24 added | ewu18 (team decision, agent session) | PR (branch `ewu18/docs-no-extraction-baselines`, stacked on #42) |
| 2026-10-16 | M2-06 owner set to paranxia919 (was TBD); plan, milestone 2 index and STATUS updated together | paranxia919 (`docs/worklog/paranxia919/1016.md`) | this PR |
| 2026-10-17 | M2-04 and M2-05 closed as `done`: the team changed both plans while working and delivered the guideline, tools, `examples_v1` and the complete `ext_doc_v1` run (PR 47). Team decision: no human verification of the extraction output (ADR-0010 rejected), so the M2-04 pilot, verification, recall read and GCS publication and the M2-05 evaluation tasks are cut; ADR-0004 accepted; M2-05 owner longtimenos. M2-04 retitled. AGENTS.md section 5, the MS2 index (C2.5 evidence, scope tiers, exit checklist), the scope-tier table, D24, M2-08.4 and M3-02 updated. M2-06.4 (resolving human-audited references) is left to its owner paranxia919, whose open resolver branch edits that plan | juyuanjuyuan (team decision, `docs/worklog/juyuanjuyuan/1017.md`) | [PR #48](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/pull/48) |
| 2026-10-17 | M2-06 `in-progress`: resolver v0 built and run on `ext_doc_v1`; rule ADR-0012 (proposed); M2-06.4's human-verified comparison cut with ADR-0010's rejection | paranxia919 (`docs/worklog/paranxia919/1016.md`, `1017.md`) | PR 49 |
| 2026-10-17 | M2-06 `done`: resolver v0 in the sample stack (M2-06.5); verdicts published as `labels/resolve_v0/` | paranxia919 (`docs/worklog/paranxia919/1017.md`) | container PR |
| 2026-10-17 | M2-09 rescoped by team decision: development uses four numeric baselines (always fulfilled, base rate, guidance midpoint, prior surprise); the pretrained-LLM outcome baseline has no eligible development claims under the release-date rule and is scored once on the held-out test in M4-02 with a model released before 2025-01-01. Updated the M2-09 title, MS2 goal and scope tier, the dependency graph label, M2-01.7, M2-07, M2-08.1, M3-04.3/.6, M4-01.3 and the MS2 index | ewu18 (M2-09 owner) | [PR #51](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/pull/51) |
| 2026-10-17 | LLM outcome-baseline eligibility proposed to change from release date to documented pretraining cutoff (ADR-0013, proposed; AGENTS.md section 5 and `skills/3` reworded); gpt-oss-120b and gpt-oss-20b predeclared for M4-02; M2-09.7 knowledge probe added. Updated D5, M2-09, M3-04.3, M4-01, M4-02, M5-05, M5-09 and the protocol | ewu18 (M2-09 owner) | [PR #52](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/pull/52) |
| 2026-10-18 | Knowledge probe for the LLM outcome baselines cancelled (team decision; ADR-0013 option 4 rejected): M2-09.7 cut, protocol section 5.1 removed, AGENTS.md section 5 and `skills/3` no longer require a probe; gpt-oss-120b and gpt-oss-20b stay predeclared. M2-09, M4-02 and M5-05 synced | team decision, ewu18 (M2-09 owner) | [PR #52](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/pull/52) |
| 2026-10-18 | ADR-0013 accepted (team, 2026-10-18; PR #52 merged): LLM outcome baselines eligible by documented pretraining cutoff, no knowledge probe; gpt-oss-120b and gpt-oss-20b. "proposed" removed from current text in plans, protocol, STATUS and the predict README | ewu18 | [PR #57](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/pull/57) |
| 2026-10-18 | D1 decided by the TF's answer (ADR-0014): rule-based baselines on development plus the LLM baseline on the held-out test meet the MS2 baseline requirement; M2-09.6 closed without fitting. MS2 index, M2-08, M2-09 and STATUS synced | ewu18 | [PR #58](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/pull/58) |
| 2026-10-19 | M2-01 `done` (roll-up authorized by the owner juyuanjuyuan): M2-01.6 closed by ewu18's real amd64 run of `main` `9ce1a01` (all eight images, sample stack with extract and the M2-07 app, ingest and process `--help`) with emilyyyliuu's M2-08.5 cold run as the arm64 second host. MS2 index, `docs/pipeline.md` and STATUS synced | ewu18 | [PR #62](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/pull/62) |
| 2026-10-19 | Team decision: gpt-oss-120b outcome baseline scored on the held-out test now, before the predictor exists (ADR-0015); M2-09.8 added, M4-02.8 reuses the result; D5 row updated (Vertex AI, paid by ewu18) | team decision, ewu18 |
| 2026-10-19 | D5: the gpt-oss-120b held-out run uses Vertex AI in the team project `ac215-508218` with a cap of $10 (agreed by juyuanjuyuan); ADR-0015, M2-09.8 and protocol section 5 updated | juyuanjuyuan, ewu18 |
| 2026-10-19 | gpt-oss-120b held-out run done (M2-09.8: accuracy 0.839 vs 0.966 always fulfilled); gpt-oss-20b withdrawn before any held-out run (ADR-0015 condition 2); D5 row, M2-09, M4-02.8 updated | ewu18 |
| 2026-10-19 | D25 added (expand the company set; open, needs team decision, ADR and AGENTS.md section 5 change); M2-09.9 added: next LLM baseline variant with macro context known at t0 (depends on D23). MS2 baseline numbers will change if D25 is adopted | ewu18 |
| 2026-10-25 | D14 decided by the team: backfill the non-2.02 earnings 8-Ks and keep them in every run (ADR-0018, fetcher `edgar-v0.4`); M5-04.1 done, M5-04 and M3-01 current-state lines and the MS5 index updated | juyuanjuyuan (team decision) |
| 2026-10-27 | ADR-0017 accepted by the team (the owner confirmed A2 and F2; on 2026-10-28 the owner revised A1 to company claims like the `ext_doc_v1` shards): D5 decided for extraction (provider and caps, A1-A4), D17 decided (separate top-level prefixes, C2), D25 process part recorded (F1; about 300 companies planned from a list the owner supplies; added companies treated as the 50 are; the selection rule stays open). M2-05, M3-01, M3-02, M3-03, M5-04, the MS3 index, `docs/architecture.md`, `docs/data-versioning.md` and STATUS synced; M3-04, M3-05, M4-01, M4-02 and M5-03 checked, no change | juyuanjuyuan (team decision) | [PR #70](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/pull/70) |
| 2026-10-28 | ADR-0017 A1: only extraction is claimed by company; one operator runs ingest, the audit stage, `process` and resolve once for all companies (SEC limit of 10 requests/second across all workers; one processed run downstream). D5 row and STATUS open decision 13 synced | juyuanjuyuan (owner) | [PR #71](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/pull/71) |
| 2026-10-29 | MS3 plan owners assigned by the team: M3-01 ewu18, M3-02 paranxia919, M3-03 emilyyyliuu, M3-04 longtimenos, M3-05 juyuanjuyuan (M3-06 stays TBD). Team decision: every decision in M3-04, D8 included, is made by the whole team, not by its owner alone. Plan headers and Audit logs of M3-01 to M3-05, the MS3 index, the D8 row and the STATUS stage owners synced; tasks, dates, dependencies and statuses unchanged | juyuanjuyuan (team decision) | [PR #76](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/pull/76) |
| 2026-10-29 | D25 decided by the team (ADR-0020): the 300 companies of PR #77 are added to the 50 (350, keyed by CIK), in MS3; three-column reporting; extraction claims `ext_doc_v1_d25` (75 companies each for four teammates, the 50's not-yet-extracted filings for emilyyyliuu); the cap per added company is $40 (ADR-0017 A3 amended); AGENTS.md sections 5 and 6.3 changed. D5 and D25 rows, M2-09, M3-01, M3-02, M3-04, M4-02, M5-04, the MS3 index and STATUS synced | juyuanjuyuan (team decision) | [PR #78](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/pull/78) |
| 2026-11-03 | M3-05 `in-progress`: API contract v1 (ADR-0021, proposed), Cloud Logging lines, tests and the Cloud Run deploy commands on PR #94; the deploy waits for D10 and D11. M3-05 plan, MS3 index, `docs/architecture.md` and STATUS synced; dates and dependencies unchanged | juyuanjuyuan (`docs/worklog/juyuanjuyuan/1103.md`) | [PR #94](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/pull/94) |
| 2026-11-06 | M3-05: internal due date moved from 2026-11-06 to 2026-11-11 (the rest waits for the ADR-0021 review, the label store and the M3-04 predictor); D10 Cloud Run line item decided (USD 10 until the end of the course; M3-05 added to its Blocks column; the other plans D10 blocks have no Cloud Run spend, so they are unchanged); M3-05.6 done. M3-05 plan, MS3 index and STATUS synced | juyuanjuyuan (`docs/worklog/juyuanjuyuan/1106.md`) | #94 |
| 2026-11-07 | D11 decided for MS3 by the TF's answer (ADR-0024): the Cloud Run API stays public, unauthenticated and read-only. The MS5 (GKE) part is re-confirmed at the 11-17 MS5 audit. M3-05 (current state, M3-05.3, assumption 2, decision table), M3-06.1, M5-01, the MS3 and MS5 indexes, STATUS and `deploy/cloudrun/README.md` synced; statuses, owners, dates and dependencies unchanged | juyuanjuyuan (`docs/worklog/juyuanjuyuan/1107.md`) | [PR #108](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/pull/108) |
| 2026-11-08 | D4 decided (W&B) and D10's Vertex line item decided (CPU only, USD 10 for M3-03 in MS3) by the team, ADR-0026. M3-03 `in-progress` (emilyyyliuu); its Decisions table updated. | emilyyyliuu | #111 |
| 2026-11-09 | M3-05 `done`: all seven tasks are done. ADR-0021 (API contract 1.1.0) was accepted by longtimenos and emilyyyliuu. The service serves the label store and the M3-04 v0 predictions (revision `claimledger-api-00006-wf9`). M3-05 plan, MS3 index, STATUS and `docs/architecture.md` synced; owners, dates and dependencies unchanged | juyuanjuyuan (`docs/worklog/juyuanjuyuan/1109.md`) | [PR #115](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/pull/115) |
| 2026-11-11 | M3-04 `done`: D8 decided by the team (ADR-0028: quantile LightGBM on the surprise against the guidance midpoint, split-conformal intervals per claim kind); M3-04.3 (linear quantile baseline) and M3-04.5 (adaptive conformal inference, not adopted) done. Plans in D8's Blocks column synced: M3-03 and M4-01 (Audit logs), M3-04; MS3 and MS4 indexes and STATUS synced; owners, dates and dependencies unchanged | longtimenos (`docs/worklog/longtimenos/1111.md`) | #123 |
| 2026-11-11 | M3-06 owner set to paranxia919 (was TBD), status `in-progress`; its Current state replaced with what exists on `main`. MS3 index (row and Audit status), roadmap row and STATUS synced; tasks, dates and dependencies unchanged | paranxia919 (`docs/worklog/paranxia919/1111.md`) | [PR #125](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/pull/125) |
| 2026-11-11 | M3-03 `done`: M3-03.3 (least-privilege job identity) and the optional M3-03.6 cut for MS3 with reasons; every other task done (PRs #111, #116). MS3 index, plan and STATUS synced; dates and dependencies unchanged | emilyyyliuu (`docs/worklog/emilyyyliuu/1111.md`) | [PR #128](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/pull/128) |
| 2026-11-11 | M3-02 `in-progress` (was `proposed`): .1, .3, .4 and .6 done against what was delivered, .5 cut, .2 deferred to MS4 (next to M4-02.4), .10 waits for D7; Current state replaced. MS3 index (row and Audit status), roadmap row and STATUS synced; owner, dates and dependencies unchanged | paranxia919 (`docs/worklog/paranxia919/1111.md`) | [PR #130](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/pull/130) |
| 2026-11-12 | M3-01: ADR-0023 accepted and M3-01.7 `done` (the course-minimum split and schema are complete); .1, .4, .5, .9 and the basis check of .10 stay open in MS3; plan stays `in-progress`. MS3 index text and STATUS synced; owner, dates and dependencies unchanged | ewu18 (`docs/worklog/ewu18/1112.md`) | PR #134 |
| 2026-11-12 | D6 decided by the team (ADR-0029): gross margin is the second scored family (M3-01.4, from the current `processed/`), capex the third with the next processed run (M3-01.1, the `src/process` owner adds the column); gross-margin basis `GAAP` or `unclear` scorable; quality gates before any gross-margin verdict is reported. M3-01 plan (.1, .4, Current state, Audit log), MS3 index, STATUS and AGENTS.md section 5 synced; owners, dates and dependencies unchanged | ewu18 (`docs/worklog/ewu18/1112.md`) | this PR |
| 2026-11-12 | D7 decided by the `src/process` owner (ADR-0030): `revenue_rules.PRODUCTION` is the R2 guard (0.9 over the priority concepts); first used by the next processed run (M3-01.1, with ADR-0029's capex column) after two gates on the owner's machine (cache tests; a local `--compare-with proc_20261104_r1` run listing every changed period and hold). M3-01 plan, MS3 index, STATUS and the process README synced; owners, dates and dependencies unchanged | ewu18 (`docs/worklog/ewu18/1112.md`) | this PR |
| 2026-11-12 | MS4 owners set by the team (the plan files, the MS4 index and this table): M4-01 ewu18, M4-02 paranxia919, M4-03 emilyyyliuu, M4-04 juyuanjuyuan, M4-05 ewu18, M4-06 emilyyyliuu, M4-07 juyuanjuyuan, M4-08 longtimenos, M4-09 the whole team, M4-10 paranxia919. Added M4-11 (dynamic probability, longtimenos); M4-05 depends on it. D12 decided go (ADR-0031): M4-04 moves from stretch to project work. No reviewers assigned | paranxia919 (team decision, `docs/worklog/paranxia919/1112.md`) | this PR |
| 2026-11-12 | D26 decided by the team (ADR-0032): every claim a documented method can verify is resolved and may be used, GAAP or non-GAAP, numeric or not; sources XBRL, company SEC filings, then web; `verdict_source` and evidence on every verdict; a reviewed method spec before use. AGENTS.md sections 1, 5 and 6.1 rewritten; register row D26; M3-01, M4-01 and M4-03 Audit logs and STATUS synced; owners, dates and dependencies unchanged | ewu18 (`docs/worklog/ewu18/1112.md`) | this PR |
| 2026-11-12 | M3-01: no human checks (team decision): .9 cut, .10 done without the basis check, .4 and .5 without blind checks; title drops "and a larger audit"; MS3 index row synced; status, owner, dates and dependencies unchanged | ewu18 (`docs/worklog/ewu18/1112.md`) | this PR |
| 2026-11-12 | MS4 split v8 (team): added M4-12 (non-GAAP verdicts from the company's release, ADR-0032 steps 1-2, paranxia919) and M4-13 (non-numeric verdicts from later SEC filing text, then web, steps 3-4, longtimenos); M4-02 owner juyuanjuyuan, M4-08 owner ewu18; M4-03 and M4-05 depend on M4-12 and M4-13; D26 row's Blocks names them | paranxia919 (team decision, `docs/worklog/paranxia919/1112.md`) | this PR |
| 2026-11-12 | Team decisions for MS4 and later (not the MS3 submission): a withdrawn claim counts as `not_fulfilled`, and one that names no metric withdraws all guidance (ADR-0035); D13 separate prospective set (ADR-0036); D20 (a), research statistics only (ADR-0037); D23 the vintage known at t0, Philadelphia Fed real-time data approved (ADR-0038); D5 USD 100 for LLM API calls in MS4, D10 USD 10 for MS4 cloud experiment jobs and the GKE line when M5-01 needs it (ADR-0039); D19 deferred; D22 no fine-tuning for now (ADR-0040). ADR-0003, 0008, 0011, 0012 and 0027 accepted (0027 also as training data); ADR-0016 rejected; ADR-0023 confirmed by the consumer; ADR-0028 confirmed by the team. No human checks in the data part: M3-02.2 and M4-02.5 cut, M4-02.4 automated checks only, ADR-0029 and ADR-0032 amended; licensing follows AGENTS.md since PR #145 (ADR-0032, D26 row, M4-04, M4-13, M5-09). Each guidance version keeps its own prediction (M4-01, M4-11). Register rows D5, D10, D13, D19, D20, D22, D23, D24 and D26; the MS4 and MS5 indexes, the affected plans and STATUS synced; owners, dates and dependencies unchanged | longtimenos (team decisions, `docs/worklog/longtimenos/1112.md`) | this PR |
| 2026-11-12 | M3-01 `done` (owner's decision): its remaining capex work, M3-01.1 (the bundled processed run with the capex column, D7's first use) and the capex half of M3-01.4, moves to a new MS4 plan M4-14 (owner ewu18, internal due 2026-11-20, depends on M3-01); D6 and D7 rows' "Blocks" point to M4-14; MS3 and MS4 indexes, graph and STATUS synced | ewu18 (`docs/worklog/ewu18/1112.md`) | this PR |
| 2026-11-17 | D27 added, proposed (ADR-0041): the outcome predictor aims to beat the analysts' consensus; I/B/E/S for research only, never served; the headline comparison is fixed in the ADR and the final test is the prospective set. Decisions tables of M4-01, M4-02, M4-11 and M5-05 updated. | longtimenos | _TBD_ |
| 2026-11-18 | D27 revised, still proposed (ADR-0041): I/B/E/S and CRSP features may feed the served model, which shows only its probability; the prospective-set headline is against the stronger consensus-only model B1, with B0 also reported. Decisions tables of M4-01, M4-02, M4-11 and M5-05 updated. | longtimenos | _TBD_ |
| 2026-11-18 | M4-01 now depends on M4-14: protocol decision D-1 (longtimenos; the team confirms) makes the M4-14.3 run M4-01's label run. Dates unchanged (M4-14 internal due 2026-11-20, freeze 2026-11-23). |
| 2026-11-23 | D27 decided: ADR-0041 accepted by longtimenos after asking the team (the analysts' consensus as a benchmark; licensed features may feed the served model, which shows only its probability). AGENTS.md section 5 names the benchmark; ADR-0028's display rule no longer governs the served probability. Decisions tables of M4-01, M4-02, M4-11 and M5-05 updated. | longtimenos (`docs/worklog/longtimenos/1123.md`) | this PR |
| 2026-11-23 | M5-03 owner longtimenos (was TBD), status `in-progress`: promotion gate and model pointer; thresholds in ADR-0047 (proposed). Index row synced. | longtimenos (`docs/worklog/longtimenos/1123.md`) | this PR |
| 2026-11-23 | ADR-0047 (promotion gate of a retrained predictor) accepted by longtimenos; M5-03.1 done. M5-03 stays `in-progress`. | longtimenos (`docs/worklog/longtimenos/1123.md`) | this PR |
| 2026-11-20 | Added M4-15 (outcome predictor for every scored metric family: gross margin, capex, non-GAAP, non-numeric, directional; owner longtimenos, internal due 2026-11-27, depends on M4-11, M4-12, M4-13, M4-14), outside the 2026-11-23 freeze; ADR-0043 proposed (the team confirms). M4 index, graph and STATUS synced | longtimenos (`docs/worklog/longtimenos/1120.md`) | this PR |
| 2026-11-23 | ADR-0043 (the outcome predictor covers every scored family, outside the freeze) accepted by longtimenos after asking the team; M4-15.1 done. M4-15 stays `in-progress`; no date or dependency changes. | longtimenos (`docs/worklog/longtimenos/1123.md`) | this PR |
| 2026-11-23 | M4-15 `done`: M4-15.3 (company size, the measure's XBRL history), M4-15.4 (TabPFN for fits of at most 10,000 rows), M4-15.5 (results of run `m415_families_20261123_r4` on the final label run `labels_20261123_r2`) and M4-15.8 (serving bundle and the API's predictions table, built locally; the main session publishes them). No date or dependency changes. M4 index synced. | longtimenos (`docs/worklog/longtimenos/1123.md`) | this PR |
| 2026-11-20 | M4-14 `done` (longtimenos, on the owners' agreement): `proc_20261120_r1` (M4-14.1), the capex rule ADR-0045 (M4-14.2, proposed), `labels_20261120_r6` (M4-14.3). Status rows of the index and the roadmap set to `done`. |
| 2026-11-22 | M4-14 back to `in-progress` (longtimenos): task M4-14.6 added, the label run with the 6 companies `proc_20261120_r1` brought back (extraction `ext_doc_v1_d25c`, M3-02.10). Status rows of the index and the roadmap set to `in-progress`. |
| 2026-11-22 | M4-14 `done` again (longtimenos): M4-14.6 published `labels_20261122_r2`. Status rows of the index and the roadmap set to `done`. |
| 2026-11-22 | M4-14 back to `in-progress` (longtimenos): task M4-14.7 added, the 5 companies `proc_20261120_r1` holds back in a new processed run with their out-of-range gross-margin periods quarantined (ADR-0046, proposed). Status rows of the index and the roadmap set to `in-progress`. |
| 2026-11-23 | M3-02 `done` (longtimenos): M3-02.10's last 5 companies (FF, GNE, MGPI, PDLI, SRNE) extracted as `ext_doc_v1_d25d` after `proc_20261122_r1` brought them back. Status rows of the index and the roadmap set to `done`. |
| 2026-11-23 | M4-14 `done` (longtimenos): M4-14.7 published `proc_20261122_r1` (ADR-0046, proposed) and M4-14.8 `labels_20261123_r2` (all 350 companies). Status rows of the index and the roadmap set to `done`. |
| 2026-11-23 | ADR-0045 (capex rule, `resolve_v5`), ADR-0046 (D7 quarantine of out-of-range gross-margin periods) and the ADR-0035 item 5 amendment (no-metric withdrawals spare M4-13 event claims) accepted by longtimenos after asking the team. No plan status, date or dependency changes. | longtimenos (`docs/worklog/longtimenos/1123.md`) | this PR |
| 2026-11-23 | M5-04 owner longtimenos (was TBD), status `in-progress`: the first incremental update runs now for the filings after 2026-10-29. Index row synced. | longtimenos (`docs/worklog/longtimenos/1123.md`) | this PR |
| 2026-11-23 | M4-05 `in-progress` (as in PR #176): longtimenos implements the `dynamic` block of the 1.2.0 draft and a new `family_probability` block (contract 1.2.0, additive). Index row synced. | longtimenos (`docs/worklog/longtimenos/1123.md`) | this PR |
| 2026-11-24 | M4-01 `done`: M4-01.2-.4 closed (the work was finished on 2026-11-23; M4-01.4's LLM comparison is M4-02's, its preprocessing-error analysis is not done by the team decision of 2026-11-12). Index row synced. | longtimenos (`docs/worklog/longtimenos/1124.md`) | this PR |
| 2026-11-24 | M4-15.10 added and done: one unified model for all families against the per-family models; longtimenos chose, after run r4, to serve the variant with the lowest claim-weighted Brier (ADR-0043 amendment). The unified TabPFN 3.5 with one Platt map is kept; bundle `m415_bundle_20261124_r1` and serving tables `serving_20261124_r2` published create-only. M4-15 stays `done`; no date or dependency changes. | longtimenos (`docs/worklog/longtimenos/1124.md`) | #226 |
| 2026-11-26 | M4-13 `done`: M4-13.1 closed (the method spec is the frozen v3 configuration and its prompts); M4-13.5's hand-checked sample was cut for MS4 on 2026-11-24. Index row synced. | longtimenos (agent session), this PR |
| 2026-11-26 | M4-02 `done` (juyuanjuyuan): every candidate of `ms4_heldout_v1` ran once (`a0` 2026-11-25; `b2` and `analyst` 2026-11-26 on longtimenos' machine, PR #234); report `docs/experiments/ms4-heldout.md` complete; the code freeze of `src/eval`, `src/predict` and `src/resolve/split.py` ends. Status rows of the index and the roadmap set to `done`. | juyuanjuyuan (`docs/worklog/juyuanjuyuan/1126.md`) | this PR |
| 2026-11-27 | D27: ADR-0041's addendum of 2026-11-24 accepted after juyuanjuyuan's review of PR #232 (licensed data may be stored in the private bucket and used by the weekly cloud run; the API shows three probabilities). M4-11's audit log says so; M4-01, M4-02 and M5-05 need no change. | longtimenos (`docs/worklog/longtimenos/1127.md`) | #239 |
| 2026-11-27 | M4-11 `done`: M4-11.5 closed after the M4-05 owner (ewu18) agreed the API fields (#176 comment of 2026-11-24; review on PR #232). Index row synced. | longtimenos (`docs/worklog/longtimenos/1127.md`) | #240 |
| 2026-11-28 | M4-04 depends on M4-15 as well (was M4-02 only): task M4-04.9 adds event rows for the development claims of every scored family to the trading test's event table, on the owner's request; index row and dependency graph synced. Status, owner and date unchanged. The variant on these families and its held-out read are open decisions in the M4-04 plan (ADR-0043 item 8). | juyuanjuyuan (`docs/worklog/juyuanjuyuan/1128.md`) | #242 |
| 2026-11-29 | M4-06 `in-progress`: the React frontend replaces the MS2 page (scaffold, Company ledger, Claim detail, container; PR #247). MS4 index row synced. | emilyyyliuu (`docs/worklog/emilyyyliuu/1129.md`) | PR #247 |
| 2026-11-29 | M4-03 `in-progress`: new stage `src/selection/` (ladder, IPW, bounds) on development revenue claims, ADR-0050 (proposed); held-out replication after M4-02 (PR #249). MS4 index row synced. | emilyyyliuu (`docs/worklog/emilyyyliuu/1129.md`) | PR #249 |
| 2026-11-30 | M4-12 `done`: M4-12.5's hand-checked sample cut for MS4 (no human checks, as M4-13.5); M4-12.6 was done with M4-13.6 (`labels_20261120_r5`). Index row synced. | paranxia919 (plan maintenance, no log entry) | this PR |
| 2026-11-30 | M4-15 back to `in-progress`: M4-15.11 added, the one-time held-out evaluation of the served family bundle (ADR-0043 item 8 amended on the team's decision of 2026-11-30; protocol `m415_heldout_v1`); it also gives M4-04's variant V5 its held-out probabilities. Done the same day (attempt 1; four families have held-out verdicts): M4-15 `done` again. Index row synced. | longtimenos (`docs/worklog/longtimenos/1130.md`) | this PR |
| 2026-11-30 | M4-07 `done`: the Playwright browser test of the primary flow runs in CI's `system` job and Vitest in the frontend job (M4-07.3, M4-07.1); M4-07.6's evidence link stays with M4-09.4. MS4 index row synced. | juyuanjuyuan (`docs/worklog/juyuanjuyuan/1130.md`) | PR #260 |
| 2026-11-30 | M4-04 `done`: M4-04.9 (c), the held-out rows of V5 and V6 from M4-15's held-out probabilities (PR #261), ran once (no interval excludes zero); M4-04.10 done the same day. MS4 index row synced. | juyuanjuyuan (`docs/worklog/juyuanjuyuan/1130.md`) | #269 |
| 2026-12-01 | M4-10 `done`: D19 decided (ADR-0049); 16,446 explanations (16,445 LLM, 1 template) for every claim with a shown probability, `run.py check` 0 errors; M4-10.8 and the human audit cut. Register row D19, MS4 index row and `docs/STATUS.md` synced. | paranxia919 (`docs/worklog/paranxia919/1201.md`) | #255 |
| 2026-12-03 | M3-06 `done`: the owner set M3-06.1, .3 and .5-.9 `done` (MS3 submitted and presented). MS3 index row and Audit status synced. | paranxia919 | #271 |
| 2026-12-03 | M4-08 `done` by team decision (outside GitHub, recorded by ewu18): .1 to .7 `done`, .8 `cut` (no separate pass by a non-author). MS4 index row synced. | ewu18 | #272 |
| 2026-12-03 | M4-05 `done`: M4-05.9 `cut` and moved to M5-01.8 (deploy with M4-10's explanations; MS4 asks for no cloud deployment). M5-01 gains task M5-01.8 (owner ewu18). MS4 index row synced. | ewu18 | #273 |
| 2026-12-03 | M4-09 `in-progress`: MS4 is to be submitted with 2 late days (course rule: at most 2 per milestone, so the last time is 2026-12-03 10:00 PM ET); M4-09.2 (cold run, `docs/evidence/ms4/cold_run.md`) and M4-09.3 (README) done. MS4 index row synced. | juyuanjuyuan (`docs/worklog/juyuanjuyuan/1203.md`) | #270 |
| 2026-12-06 | MS5 course page refetched: showcase Mon 2026-12-14, due Tue 2026-12-15; weights video 12, blog 7.2, repository 2.4, group flair 1.2 (new, C5.9), peer evaluation 1.2 (24 points); the blog platform is no longer named. MS5 owners assigned: M5-01 juyuanjuyuan (with M5-01.8, was ewu18), M5-02 ewu18, M5-05 and M5-08 longtimenos (M5-03 and M5-04 unchanged), M5-06 emilyyyliuu (with group flair, new task M5-06.13), M5-07 paranxia919 (video) and ewu18 (blog); M5-09 not staffed. New internal dues and schedule (code freeze 12-10); the data cut-off moves to the weekly refresh of 12-07. MS5 index, all nine plans and `docs/STATUS.md` synced. | juyuanjuyuan | this PR |
| 2026-12-08 | M5-01 `in-progress`: the app runs on GKE Autopilot at https://8-233-109-244.sslip.io (M5-01.1-.5 done; .6 second-person redeploy and .8 explanation regeneration open). D10 GKE line item set by the M5-01 owner: USD 50, teardown 2026-12-16, owner juyuanjuyuan (register row D10). M5-01 plan, MS5 index (row and Audit status) synced | juyuanjuyuan (`docs/worklog/juyuanjuyuan/1208.md`) | #279 |
| 2026-12-09 | M5-04 `done` (every task done: M5-04.3 by PR #284, M5-04.2 and .7 by PR #286); M5-05 `in-progress` (M5-05.1/.2/.3/.7/.8 done). Index rows synced. | longtimenos | PR #286 |
| 2026-12-10 | M5-03 `done`: the promoted model is served on Cloud Run (refresh `refresh_20261209_r1`) and on GKE (PR #291); M5-03.5/.7 by PR #290, M5-03.6 by PR #293. Index row synced. | longtimenos | PR #293 |
| 2026-12-10 | Course template: the MS5 page (fetched 2026-12-10) links no template repository, so no layout is mapped (M5-08.2). | longtimenos | M5-08.2 |
| 2026-12-10 | M5-06 `in-progress`: phone layout (.3, real phones left), demo paths `docs/showcase/demo.md` (.6); M4-06.3 done. MS5 index row synced. | emilyyyliuu (`docs/worklog/emilyyyliuu/1210.md`) | PR #299 |
| 2026-12-11 | MS5 stretch: M5-01.7 (HPA demonstration) cut by the M5-01 owner (manual scaling, C5.1, is done in M5-01.5; code freeze; the education credit). M5-01 stays `in-progress`; index and plan synced. | juyuanjuyuan (`docs/worklog/juyuanjuyuan/1211.md`) | #309 |
| 2026-12-14 | D10 GKE line item: teardown after the course grades are final instead of Wed 2026-12-16 (graders who open the app after the 12-15 deadline still reach it); earlier if the spend nears the USD 50 cap; cap and owner unchanged. M5-01 plan and MS5 index synced. | juyuanjuyuan (`docs/worklog/juyuanjuyuan/1214.md`) | #324 |
| 2026-12-15 | Course change (fetched 2026-12-15, Ed post #178 and the course site's submit page): the blog is published on the course site AC215 Student Projects through one pull request to Harvard-IACS/AC215-Projects, open by 12-15 08:00 ET and merged by 22:00 ET. M5-07 plan (C5.6, assumption 2, decisions, M5-07.6) and the MS5 index row C5.6 updated; no date, status or owner changed. | ewu18 (`docs/worklog/ewu18/1215.md`) | #331 |

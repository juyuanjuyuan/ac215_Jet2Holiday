# docs/plans/ — roadmap and milestone plans (plans only)

This file is the **overall plan** (the roadmap) for the course milestones MS2-MS5. The detailed plans are the files in `milestone2/` ... `milestone5/`.
This folder holds plans only: what the team intends to do. What people did is recorded in the work log, `docs/worklog/<handle>/MMDD.md` (one directory per person, one file per day).
**The roadmap and the detailed plans are one document set: when you change one, you change the other in the same PR** (AGENTS.md section 9, summarized in section 10 below).

Written 2026-10-08 from the four course pages (https://harvard-iacs.github.io/2026-AC215/milestone2/ ... `milestone5/`), `docs/requirements/` and the repo state of that day.
Implementation plans remain **proposals for the team to audit**. The learning scope is decided in [ADR-0005](../decisions/ADR-0005-single-outcome-task.md): outcome prediction is the only learned task; extraction uses pretrained LLM few-shot inference. MS2 course wording was checked again on 2026-10-09; D1 tracks whether prompt adaptation satisfies its baseline requirement.

## 1. Two kinds of plan, and where the record of work lives

| Kind | Where | Written | Purpose | Status words |
|---|---|---|---|---|
| Roadmap (this file) | `docs/plans/README.md` | by the team, kept current | milestone order, dates, dependencies, decision register, scope tiers | per-row status below |
| Milestone plan | `docs/plans/milestoneN/NN-<slug>.md` (+ `README.md` index) | before the milestone starts, then audited | what to build for one workstream, mapped to course requirements and to the architecture; tasks, acceptance, assumptions, decisions | `proposed`, `audited`, `in-progress`, `done`, `dropped` |
| Work log entry (not a plan; it lives in `docs/worklog/`) | `docs/worklog/<handle>/MMDD.md`, one `##` entry per task | before each branch/PR (AGENTS.md section 2) | the execution record of one piece of work; checked by `scripts/check_worklog.py` | `planned`, `in-progress`, `done`, `continued`, `abandoned` |

A milestone plan does **not** replace a work log entry. Work flows: roadmap row -> milestone plan task `M3-02.4` -> your entry in today's day file (cite the task id in `refs:`) -> PR.
When the entry reaches `done`, flip that task's status in the milestone plan and roll the plan's status up (section 10).
`scripts/check_worklog.py` validates the entries in `docs/worklog/` and does not look at `docs/plans/`; the plans are kept consistent by the sync rule (section 10).

## 2. Calendar (course pages, fetched 2026-10-08)

| Milestone | Due (10:00 PM ET, Canvas commit hash / portal) | Branch | Course focus | Days from 2026-10-08 |
|---|---|---|---|---|
| MS2 | Tue 2026-10-20 | `milestone2` | containers, one-command pipeline, data versioning, baseline, app skeleton | 12 |
| MS3 | Thu 2026-11-12 | `milestone3` | W&B, Vertex AI training and pipelines, Cloud Run, monitoring, working API | 35 |
| MS4 | Tue 2026-12-01 | `milestone4` | frontend, GitHub Actions CI, unit/integration/system tests (>= 50% coverage on API/backend), design document | 54 |
| MS5 | Showcase Thu 2026-12-10; due Fri 2026-12-11 (no late submissions) | `main` | Kubernetes, CI/CD deploy on merge (>= 70% coverage), ML workflow with gates, video, blog, peer review, booth | 64 |

Each of MS2-MS4 is a 15-minute TF presentation with Q&A on the slides **and the repository**; every member must be able to answer on every part. No rubric is published for MS2-MS4: confirm it with the TF.
MS5 weights: repository 10, video 7, blog 4, showcase 5 (26 points).
The course template repo link is still "[ADD LINK]" on all four pages. If it appears, map our layout onto it in a PR; do not restructure silently.
The proposals' milestone dates were "TBD (course calendar)"; the table above closes that open question.

## 3. Roadmap

Plan ids are `M<milestone>-<nn>`. Owners are `TBD` until the team assigns them at the audit meeting (`docs/STATUS.md` names owners only for ingest/process: juyuan).
"Course" lists the requirement ids in the milestone index (`C2.x` ...). Status is the plan's own `status`; keep it equal to the plan file's header (section 10).

### MS2 — due 2026-10-20: "it runs from one command, and a baseline exists"

Goal: one-command no-network sample pipeline from processed data through cached few-shot extraction, an ordinary LLM outcome prediction and XBRL scoring to the app skeleton. Live calls are explicit/capped. Human examples and independent audits check preprocessing; M2-09 reports the outcome baseline without weight training. D1/TF confirms the course interpretation of adaptation.

| Plan | File | Stage | Owner | Internal due | Depends on | Course | Status |
|---|---|---|---|---|---|---|---|---|
| M2-01 Containerize every pipeline component and run the pipeline with one command | `milestone2/01-containers-and-compose.md` | mlops | juyuan | 2026-10-16 | M2-02 | C2.2, C2.3 | proposed |
| M2-02 Record the data version every container reads and writes | `milestone2/02-data-versioning.md` | mlops | juyuan | 2026-10-13 | — | C2.4 | proposed |
| M2-03 A local container environment, setup documentation and a screenshot of running containers | `milestone2/03-environment-and-setup.md` | infra | juyuan | 2026-10-12 | — | C2.1 | in-progress |
| M2-04 Extraction examples and an independent quality audit | `milestone2/04-seed-annotation.md` | annotate | TBD | 2026-10-14 | — | C2.5 | proposed |
| M2-05 LLM few-shot extraction and preprocessing quality | `milestone2/05-baseline-extraction.md` | extract | TBD | 2026-10-16 | M2-04 | C2.5 | proposed |
| M2-06 Resolver v0 - check revenue guidance against first-reported XBRL | `milestone2/06-resolver-v0-revenue.md` | resolve | TBD | 2026-10-16 | M2-05 | C2.5 | proposed |
| M2-07 Wireframes and a minimal working app (API plus static UI) over the sample data | `milestone2/07-app-skeleton.md` | api/web | TBD | 2026-10-16 | M2-06, M2-09 | C2.6 | proposed |
| M2-08 MS2 submission, evidence pack, slides and Q&A preparation | `milestone2/08-delivery-and-presentation.md` | docs | TBD | 2026-10-19 | M2-01, M2-02, M2-03, M2-05, M2-07, M2-09 | C2.7, C2.8 | proposed |
| M2-09 Outcome prediction baseline with a pretrained LLM | `milestone2/09-outcome-llm-baseline.md` | predict | TBD | 2026-10-16 | M2-05, M2-06 | C2.5 | proposed |
### MS3 — due 2026-11-12: "a working backend"

Goal: versioned LLM few-shot batch extraction; resolver v1 and XBRL numerical label store; trained outcome predictor with uncertainty compared with the ordinary LLM baseline; tracked Vertex outcome training/pipeline; prediction API on Cloud Run with logs/tests. No trained extractor.

| Plan | File | Stage | Owner | Internal due | Depends on | Course | Status |
|---|---|---|---|---|---|---|---|---|
| M3-01 Resolver v1 - tiers, claim lineage, withdrawn detection, label store, splits and a larger audit | `milestone3/01-resolver-v1-and-label-store.md` | resolve | TBD | 2026-11-03 | M2-06, M3-02 | (project) | proposed |
| M3-02 LLM few-shot batch extraction and quality control | `milestone3/02-extractor-lora.md` | extract | TBD | 2026-11-02 | M2-04, M2-05 | (project) | proposed |
| M3-03 Outcome training, experiment tracking and Vertex pipeline | `milestone3/03-vertex-pipeline-and-tracking.md` | mlops | TBD | 2026-11-06 | M2-01, M2-02, M2-03, M3-01, M3-04 | C3.1, C3.2, C3.3, C3.5 | proposed |
| M3-04 Outcome predictor v0 with numerical targets and conformal intervals | `milestone3/04-predictor-v0-conformal.md` | predict | TBD | 2026-11-05 | M3-01, M2-09 | C3.1, C3.2, C3.7 | proposed |
| M3-05 Prediction API v1 on Cloud Run with Cloud Logging, tests and documented redeploy | `milestone3/05-api-cloud-run-monitoring.md` | api/mlops | TBD | 2026-11-06 | M2-07, M3-04 | C3.4, C3.6, C3.7 | proposed |
| M3-06 MS3 README, evidence, submission and TF presentation | `milestone3/06-delivery-and-presentation.md` | docs | TBD | 2026-11-11 | M3-01, M3-02, M3-03, M3-04, M3-05 | C3.8, C3.9, C3.10 | proposed |
### MS4 — due 2026-12-01: "an application, tested, deployment-ready"

Goal: React frontend with the five screens; API v2 with a frozen contract; GitHub Actions CI with tests and >= 50% coverage on API/backend; the application design document; outcome predictor experiments, feature/calibration ablations and pipeline freeze; the one-time held-out evaluation; selection correction; trading test per decision D12.

| Plan | File | Stage | Owner | Internal due | Depends on | Course | Status |
|---|---|---|---|---|---|---|---|---|
| M4-01 Outcome predictor experiments, ablations and candidate freeze | `milestone4/01-lora-grid-and-ablations.md` | predict | TBD | 2026-11-23 | M3-01, M3-03, M3-04 | (project) | proposed |
| M4-02 Held-out outcome evaluation with frozen pipeline versions | `milestone4/02-heldout-evaluation.md` | eval | TBD | 2026-11-25 | M4-01, M3-04, M3-01 | (project) | proposed |
| M4-03 Selection-bias correction - resolvability ladder, inverse probability weighting and assumption-free bounds | `milestone4/03-selection-correction.md` | selection | TBD | 2026-11-27 | M3-01, M3-02 | (project) | proposed |
| M4-04 Trading-strategy test - does the predicted probability add information beyond prices (go / no-go) | `milestone4/04-trading-backtest.md` | eval | TBD | 2026-11-28 | M4-02 | (project) | proposed |
| M4-05 API v2 - the data every screen needs, a frozen contract and contract tests | `milestone4/05-api-v2-and-contract.md` | api | TBD | 2026-11-24 | M3-05, M3-04 | C4.2 | proposed |
| M4-06 React frontend with the five screens, usable states and its own tests | `milestone4/06-frontend.md` | web | TBD | 2026-11-26 | M4-05 | C4.2 | proposed |
| M4-07 GitHub Actions CI (build, lint, test, coverage) and the automated test suite with its documentation | `milestone4/07-ci-and-testing.md` | mlops | TBD | 2026-11-27 | M2-01 | C4.3, C4.4, C4.5 | proposed |
| M4-08 Application design document (the seven parts the course asks for), verified against the code | `milestone4/08-design-document.md` | docs | TBD | 2026-11-28 | M4-05, M4-06 | C4.1 | proposed |
| M4-09 MS4 deployment-readiness check, README, submission and TF presentation | `milestone4/09-delivery-and-presentation.md` | docs | TBD | 2026-11-30 | M4-05, M4-06, M4-07, M4-08 | C4.6, C4.7 | proposed |
### MS5 — showcase 2026-12-10, due 2026-12-11: "deployed, automated, shown"

Goal: GKE deployment with a scaling demo; CI/CD that deploys on merge with >= 70% coverage; retraining and promotion gated by thresholds; incremental ingest and rescoring with Q3-2026 claims; final evaluation; booth with public URL and QR code; 6-minute video, blog, peer review.

| Plan | File | Stage | Owner | Internal due | Depends on | Course | Status |
|---|---|---|---|---|---|---|---|---|
| M5-01 Deploy the application on GKE, document the commands, and demonstrate manual scaling | `milestone5/01-gke-deployment-and-scaling.md` | mlops | TBD | 2026-12-04 | M4-07, M4-09 | C5.1 | proposed |
| M5-02 CI/CD - tests on every container and PR, 70% coverage, deploy to GKE on merge to main | `milestone5/02-cicd-and-coverage.md` | mlops | TBD | 2026-12-04 | M4-07, M5-01 | C5.2 | proposed |
| M5-03 ML workflow - automated retraining and a promotion gate so only qualifying models deploy | `milestone5/03-ml-workflow-retrain-and-gates.md` | mlops | TBD | 2026-12-04 | M3-03, M5-02, M5-04 | C5.3 | proposed |
| M5-04 Incremental ingest of new filings, a new processed run, extraction of new filings only, resolution and rescoring | `milestone5/04-incremental-ingest-and-rescoring.md` | ingest/process | TBD | 2026-12-04 | M3-01, M3-02, M3-03 | C5.3 | proposed |
| M5-05 Final evaluation on the prospective set, and the final report that every other deliverable quotes | `milestone5/05-final-evaluation-and-report.md` | eval | TBD | 2026-12-06 | M4-02, M4-03, M5-04 | (project) | proposed |
| M5-06 Showcase booth - public URL, QR code, demo script, fallbacks and rehearsals | `milestone5/06-showcase.md` | web/mlops | TBD | 2026-12-09 | M5-01, M5-05 | C5.8 | proposed |
| M5-07 Six-minute video, 600-800 word Medium post, self and peer review forms, and the submission package | `milestone5/07-video-blog-peer-review.md` | docs | TBD | 2026-12-09 | M5-05, M5-06 | C5.5, C5.6, C5.7 | proposed |
| M5-08 Release gate, final README, repository hygiene and teardown plan | `milestone5/08-release-gate-and-final-repo.md` | docs | TBD | 2026-12-09 | M5-01, M5-02, M5-03, M5-04, M5-05, M5-06, M5-07 | C5.4 | proposed |
## 4. Critical path and dependencies

```mermaid
flowchart LR
  M204["M2-04 prompt examples + independent audit"] --> M205["M2-05 few-shot extraction"]
  M205 --> M206["M2-06 XBRL resolver v0"]
  M205 --> M209["M2-09 ordinary LLM outcome baseline"]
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
  M402 --> M404["M4-04 trading test if go"]
  M303 --> M503["M5-03 outcome retrain + gates"]
  M207 --> M305["M3-05 API on Cloud Run"]
  M305 --> M405["M4-05 API v2"] --> M406["M4-06 frontend"]
  M405 --> M407["M4-07 CI + tests"] --> M501["M5-01 GKE"] --> M502["M5-02 CI/CD"]
  M504["M5-04 incremental inference + resolution"] --> M505["M5-05 prospective evaluation"]
  M402 --> M505
  M501 --> M506["M5-06 booth"]
```

Critical path: validate prompt examples/schema -> extract structured claims -> resolve actual XBRL outcomes -> build chronological training/calibration data -> train/compare outcome predictors -> freeze pipeline -> final evaluation. The MS2 ordinary-LLM baseline uses the same outcome task but no weight fitting. GPU quota and extraction training-data distillation are absent.
Start now: D1/TF answer on baseline adaptation, D5 model/release-date and API caps, and a development sample that can be resolved. Complete label-schema/split work on resolver v0 while batch extraction continues. D6/D7 and the MS3 CPU-training/cloud budget remain due 2026-10-27.

## 5. Scope tiers (what to cut first)

The course imposes infrastructure, baseline/training evidence and delivery requirements; it does not mandate extractor fine-tuning or 300 extraction gold rows. Prompt adaptation's MS2 compliance remains unconfirmed until D1/M2-08.1 records the TF answer.

| Milestone | Course minimum / required evidence | Project data/model work | Stretch |
|---|---|---|---|
| MS2 | M2-01/02/03/07/08; C2.5 baseline scripts and logs via M2-09, subject to TF adaptation answer; activate M2-09.6 outcome fitting only if required | M2-04 examples/audit; M2-05 inference extraction; M2-06 actual outcome labels; M2-09 LLM outcome baseline | larger extraction audit; mock-up polish |
| MS3 | M3-03 tracked outcome training/pipeline and C3.3 applicability; M3-04 trained model/API artifact; M3-05/06; M3-01 split/schema | M3-02 batch inference/quality; richer resolver audit/tiers; conformal and development evaluation | extra prompt comparisons or calibration variants |
| MS4 | M4-05/06/07/08/09 | M4-01 outcome experiments/freeze; M4-02 final evaluation; M4-03 selection analysis | M4-04 trading test; additional outcome experiments |
| MS5 | M5-01/02/03/06/07/08; outcome retrain/promotion evidence | M5-04 versioned incremental extraction/resolution; M5-05 prospective report | HPA, canary rollout |

No milestone requires FinBERT weight fitting, extractor LoRA/adapters, distilled extraction training labels, multi-GPU extraction or a 36-run grid under ADR-0005.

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
| CI | `worklog-check` only (the former `plan-check`) | `.github/workflows/` |
| Data versioning | run ids + manifests; DVC not configured | `docs/STATUS.md` |
| Code for extract / resolve / predict / api / frontend | none | `src/` |
| Teammate access to the bucket | per Google account, granted by the bucket owner | `AGENTS.md` section 3 |

Reading of the numbers: the held-out period (claims from 2025) has on the order of 100-190 tier-3 revenue sentences, so only large effects are detectable (the detailed proposal says the same). Gross margin has too few tier-3 sentences to be a second primary family on its own: see D6.

## 7. Decision register

These are "ask first" items (AGENTS.md section 6) or choices where the two proposals disagree (`docs/requirements/README.md`). The **default** is what the plans assume if nobody objects by the date; it is a suggestion, not a decision.
Record every decided item as an ADR in `docs/decisions/` (copy `docs/decisions/TEMPLATE.md`) and put the ADR number in the "Decided" column in the same PR.

| ID | Question | Options | Suggested default | Decide by | Blocks | Decided |
|---|---|---|---|---|---|---|
| D1 | MS2 track and meaning of baseline adaptation | non-RAG prediction workflow; LLM/RAG course route; TF-approved exception | Ask TF whether scripted ordinary LLM + structured claims / few-shot adaptation meets C2.5. If fitting required, use M2-09.6 outcome regression, never extractor training | 2026-10-10 | M2-05, M2-08, M2-09 | pending TF; scope ADR-0005 |
| D2 | Data versioning | (a) run ids + manifests + `data_versions.yaml` only; (b) (a) plus DVC pointer files; (c) full DVC with remote | (a) | 2026-10-10 | M2-01, M2-02 | ADR-0002 |
| D3 | How the one-command run gets input without credentials | A: raw sample -> process (needs process changes); B: start from a processed sample, process container runs only in `full` profile | B | 2026-10-10 | M2-01 | ADR-0002 |
| D4 | Experiment tracker | W&B (team proposal, named by the course) vs another | W&B | 2026-10-27 | M3-03 | |
| D5 | LLM provider/model/release dates and separate extraction/outcome inference caps | hosted vs local pretrained model; zero/few-shot settings | approved small pilots, then separately capped batches; no training-data distillation | 2026-10-12 / 2026-10-27 | M2-05, M2-09, M3-02, M3-04, M4-02, M5-04 | scope ADR-0005; provider/caps pending |
| D6 | Second metric family | gross margin (only 41 tier-3 sentences) vs capex vs direction-only (tier 2) gross margin | decide from the count study M3-01.10; lean capex as the second scored family and gross margin as tier-2 direction | 2026-10-27 | M3-01 | |
| D7 | Revenue-concept rule (`docs/STATUS.md` open decision 1) | keep literal rule; CHTR-only override; priority-guard | owner decides; until then the literal rule (suspect rows -> `indeterminate`) | 2026-10-27 | M3-01, any new `processed/` run id | |
| D8 | Historical extractor base-model / LoRA-grid choice | former two 7-8B models and 36 runs; inference-only extraction | retired; retain id for history. Outcome model family is specified in M3-04.1 | 2026-10-09 | former M3-02, M4-01 | retired by ADR-0005 |
| D9 | Share the six `AUDIT_FILES` (privacy of the SEC User-Agent contact) | share after redaction; keep local | owner approved sharing the selected 58-file whitelist as-is in this private repository; future scripts must read the contact from the environment | 2026-10-08 | M2-01 (sample run and CI), M2-03 | ADR-0001 |
| D10 | Cloud training/deployment budget | CPU outcome Vertex jobs, Cloud Run, later GKE; new compute only if separately approved | approve each line item/cap; no extractor GPU jobs. API calls are separately capped under D5 | Vertex 2026-10-27; GKE 2026-11-17 | M3-03, M3-04, M4-01, M5-01, M5-03 | ADR-0002 (MS2 cloud part); scope ADR-0005 |
| D11 | Serving stack and auth | Cloud Run (MS3) then GKE (MS5), vs GKE only; public vs IAM-protected API | Cloud Run then GKE (the course sequence); public read-only API; confirm with the TF | 2026-10-27 | M3-05, M5-01 | |
| D12 | Trading-strategy test | core (detailed proposal) vs extension goal (team proposal); needs prices and Fama-French factors = a new data source | go/no-go on 2026-11-17 after M4-02 is frozen; default no-go if M4-01/02 are late | 2026-11-17 | M4-04 | |
| D13 | How claims whose outcomes arrive after the M4-02 cut-off (mostly Q3-2026 targets guided in 2026) are reported | added to the held-out test vs a separate "prospective" set next to the 2025+ held-out test | separate prospective set (defined once in M5-04.7); never mixed into the M4-02 held-out score | 2026-11-17 | M4-02, M5-05 | |
| D14 | Re-ingest of earnings 8-Ks missed by the Item 2.02 rule (`docs/STATUS.md` caveat 2) | backfill the 7+ known misses; accept the gap and document | document the gap in MS2-MS4; decide the backfill before the first incremental ingest | 2026-11-10 | M5-04 | |
| D15 | Where new code lives | `src/selection/`, `src/backtest/`, `src/frontend/`, `deploy/`, `docs/evidence/` | as listed; same shape as `src/process/` | 2026-10-10 | all code plans | |
| D16 | Align proposal wording and the roadmap | universe wording, "Jev" token, MS contents, dates | the team edits `docs/requirements/` by agreement; plans follow `docs/plans/` until then | 2026-10-20 | none | |
| D17 | GCS prefixes for derived layers (label store, extractions, models and pointers, predictions, serving snapshot) | new top-level prefixes (`labels/`, `extractions/`, `models/`, `serving/`), each create-only and code-generated; one `derived/` prefix; inside `processed/` | separate top-level prefixes; changes the GCS layout in AGENTS.md and `docs/architecture.md` through an ADR | 2026-10-27 | M3-01, M3-02, M3-03, M3-04, M3-05, M4-01, M5-03 | |

## 8. How this roadmap differs from the proposals (so nobody is surprised)

| Topic | Historical proposals | Current roadmap | Authority / reason |
|---|---|---|---|
| Learning scope | train extractor and outcome predictor | only outcome prediction is learned; extraction is LLM few-shot preprocessing | accepted ADR-0005, owner reporting team discussion 2026-10-09 |
| MS2 baseline | extraction baselines and hand labels | ordinary LLM predicts outcomes from structured claims; XBRL actuals score it; no weight fitting by default | team instruction; TF answer on C2.5 adaptation pending |
| MS3 | LoRA extractor plus predictor/Vertex/API | few-shot batch extraction plus trained outcome model/Vertex/API | one trained task; no extractor training prerequisite |
| MS4 experiments | 36-run extractor grid | compact outcome comparison and feature/calibration ablations | data-supported experiment size; no inherited GPU-hour estimate |
| Annotations | 300-500 extractor training seed | examples plus independent quality audit | needed to verify label-generating preprocessing, not train it |
| Trading test | core vs extension disagreement | MS4 stretch, D12 go/no-go | preserved scope decision |
| Serving/versioning | proposal differences | Cloud Run then GKE; run ids/manifests per ADR-0002 | unchanged infrastructure decisions |

## 9. Cross-cutting rules every plan inherits

All of `AGENTS.md` section 5 (invariants) and section 6 (ask first) apply. The ones the plans hit most often:
- Held-out test (claims issued from 2025-01-01): used once per frozen candidate, only in M4-02 and M5-05. Development uses time-ordered folds. Purge development claims whose outcome was reported on or after the first test issue date.
- `t0` is the EDGAR acceptance time; features use `xbrl.as_of`. Never `*_latest`.
- GCS: `raw/` and `annotations/` create-only; `processed/<run_id>/` only by code, new run id per publish. Every bucket write, cloud job and bulk LLM call is a **[SIDE EFFECT]** with a named approval in the work log entry.
- Skipped tests are not passes; "Dockerfile written" is not "image built" (`skills/5-verify.md`, `skills/4-service-and-deploy.md` section 4.4).
- Product wording: never a single company trust score; company x metric family x horizon next to the peer base rate, with sample size and uncertainty; not investment advice; a miss is not bad faith.

## 10. The sync rule (full text: AGENTS.md section 9)

A change to the roadmap and a change to a detailed plan are one change.
1. **Detailed -> roadmap.** If you change a plan's `status`, `owner`, `internal_due`, `depends_on`, `course_reqs`, its title, or add/remove/rename a plan file, update its row in section 3 above and in `milestoneN/README.md` in the same PR.
2. **Roadmap -> detailed.** If you change a date, a scope tier, a dependency, or a decision (section 7), open every plan listed in the Blocks column or the affected row and update it (and its Audit log) in the same PR.
3. **Rollup.** A plan is `done` only when all its tasks are `done` or `cut` (with a reason). Milestone index and roadmap rows show the plan's status, never their own.
4. **Work log entries.** When an entry that cites a milestone task reaches `done`, set the task row to `done` and link the entry (`docs/worklog/<handle>/MMDD.md`) and the PR.
5. **Shared record.** Anything that changes a stage's state also updates `docs/STATUS.md` (existing rule); a decided D-item gets an ADR and its number in section 7.
6. **Add a row to the "Change log" below for every roadmap-level change.**

## 11. Plan file format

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

## 12. How to audit a plan (what each teammate does)

1. Read `Goal`, `Tasks`, `Acceptance`. Then `Assumptions to verify`: run each check; write the result in the Audit log (an assumption that fails is the most valuable thing you can report).
2. For each row in `Decisions for the auditor` choose **follow** (default), **modify** (edit the plan, say why), or **reject** (mark the task `cut` or the plan `dropped` with a reason).
3. Put your handle in `reviewers`, set `status: audited` (and `owner` if you take it), add an Audit log row.
4. Apply the sync rule (section 10): roadmap row, milestone index, any affected plan, and the decision register / ADR.
5. Open a docs-only PR. Plan maintenance needs no work log entry (AGENTS.md section 9); doing the work does.

## 13. Change log

| Date | Change | By |
|---|---|---|
| 2026-10-08 | Roadmap and 31 milestone plans created (all `proposed`); sync rule added to AGENTS.md | juyuan (claude-code) |
| 2026-10-08 | D9 decided: share the selected ingest-output whitelist as-is in the private repository; ADR-0001 | juyuan (owner) |
| 2026-10-08 | Record of finished work moved out of `docs/plans/` into `docs/worklog/<handle>/MMDD.md` (one file per person per day); flat task plans migrated; `check_plan.py` and `plan-check` renamed to `check_worklog.py` and `worklog-check`; this file now holds plans only | juyuan (claude-code) |
| 2026-10-09 | Owner of M2-01, M2-02 and M2-03 set to juyuan; M2-03 audited (follow) and `in-progress`; first deliverable `docs/setup.md`; M2-01 assumption 4 changed because a GCP server (probably amd64) is planned after MS2 | juyuan (claude-code) |
| 2026-10-09 | ADR-0005: one learned outcome task, few-shot extraction, ordinary LLM outcome baseline M2-09, no extractor training/grid. Sync scopes/dependencies/decisions; MS2 course adaptation interpretation pending TF | juyuanjuyuan (Codex, owner-directed) |
| 2026-10-09 | Detailed serving/UI/CI/design/showcase tasks distinguish numerical predictions, units and later XBRL actuals; remove remaining gold-only/extract-training assumptions. M2-07 depends on M2-09; diagram shows GKE before deploy-on-merge | juyuanjuyuan (Codex, owner-directed follow-up) |

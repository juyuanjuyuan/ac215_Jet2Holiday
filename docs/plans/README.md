# docs/plans/ — roadmap and milestone plans (plans only)

This file is the **overall plan** (the roadmap) for the course milestones MS2-MS5. The detailed plans are the files in `milestone2/` ... `milestone5/`.
This folder holds plans only: what the team intends to do. What people did is recorded in the work log, `docs/worklog/<handle>/MMDD.md` (one directory per person, one file per day).
**The roadmap and the detailed plans are one document set: when you change one, you change the other in the same PR** (AGENTS.md section 9, summarized in section 10 below).

Written 2026-10-08 from the four course pages (https://harvard-iacs.github.io/2026-AC215/milestone2/ ... `milestone5/`), `docs/requirements/` and the repo state of that day.
Everything here is a **proposal for the team to audit**: follow it, modify it, or reject a part of it, and say so in the plan's Audit log.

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
Goal: one-command containerized pipeline on a small sample (raw sample -> process -> baseline extract -> revenue resolver v0 -> API + skeleton UI), data versions documented, seed labels with kappa, baseline extractors measured against them.

| Plan | File | Stage | Course | Status |
|---|---|---|---|---|
| M2-01 Containers and one-command compose | `milestone2/01-containers-and-compose.md` | mlops | C2.2 C2.3 | proposed |
| M2-02 Data versioning | `milestone2/02-data-versioning.md` | mlops | C2.4 | proposed |
| M2-03 Environment and setup (local Docker, setup docs, screenshot) | `milestone2/03-environment-and-setup.md` | infra | C2.1 | in-progress |
| M2-04 Seed annotation (300-500 spans, two annotators, kappa) | `milestone2/04-seed-annotation.md` | annotate | C2.5 | proposed |
| M2-05 Baseline extraction (rules, FinBERT-FLS, zero-shot) | `milestone2/05-baseline-extraction.md` | extract | C2.5 | in-progress |
| M2-06 Resolver v0 (revenue claims vs XBRL) | `milestone2/06-resolver-v0-revenue.md` | resolve | C2.5 | proposed |
| M2-07 App skeleton and wireframes | `milestone2/07-app-skeleton.md` | api/web | C2.6 | proposed |
| M2-08 Delivery and presentation | `milestone2/08-delivery-and-presentation.md` | docs | C2.7 C2.8 | proposed |

### MS3 — due 2026-11-12: "a working backend"
Goal: LoRA proposition generator trained on Vertex AI and tracked in W&B and compared with the baselines; resolver v1 with tiers and a label store; predictor v0 with conformal intervals; a Vertex AI Pipeline; the prediction API on Cloud Run with Cloud Logging and tests.

| Plan | File | Stage | Course | Status |
|---|---|---|---|---|
| M3-01 Resolver v1 and label store | `milestone3/01-resolver-v1-and-label-store.md` | resolve | (project) | proposed |
| M3-02 Extractor LoRA (data, training, comparison) | `milestone3/02-extractor-lora.md` | extract | C3.1 C3.2 C3.3 | proposed |
| M3-03 Vertex AI pipeline and experiment tracking | `milestone3/03-vertex-pipeline-and-tracking.md` | mlops | C3.1 C3.2 C3.5 | proposed |
| M3-04 Predictor v0 with conformal intervals | `milestone3/04-predictor-v0-conformal.md` | predict | C3.7 | proposed |
| M3-05 API, Cloud Run deployment and monitoring | `milestone3/05-api-cloud-run-monitoring.md` | api/mlops | C3.4 C3.6 C3.7 | proposed |
| M3-06 Delivery and presentation | `milestone3/06-delivery-and-presentation.md` | docs | C3.8 C3.9 C3.10 | proposed |

### MS4 — due 2026-12-01: "an application, tested, deployment-ready"
Goal: React frontend with the five screens; API v2 with a frozen contract; GitHub Actions CI with tests and >= 50% coverage on API/backend; the application design document; the full LoRA grid and ablations; the one-time held-out evaluation; selection correction; trading test per decision D12.

| Plan | File | Stage | Course | Status |
|---|---|---|---|---|
| M4-01 LoRA grid and ablations | `milestone4/01-lora-grid-and-ablations.md` | extract | (project) | proposed |
| M4-02 Held-out evaluation (once, frozen candidates) | `milestone4/02-heldout-evaluation.md` | eval | (project) | proposed |
| M4-03 Selection correction (tiers, IPW, bounds) | `milestone4/03-selection-correction.md` | selection | (project) | proposed |
| M4-04 Trading-strategy test (go/no-go D12) | `milestone4/04-trading-backtest.md` | eval | (project) | proposed |
| M4-05 API v2 and contract | `milestone4/05-api-v2-and-contract.md` | api | C4.2 | proposed |
| M4-06 Frontend (React, five screens) | `milestone4/06-frontend.md` | web | C4.2 | proposed |
| M4-07 CI and automated testing | `milestone4/07-ci-and-testing.md` | mlops | C4.3 C4.4 C4.5 | proposed |
| M4-08 Application design document | `milestone4/08-design-document.md` | docs | C4.1 | proposed |
| M4-09 Delivery, deployment-readiness and presentation | `milestone4/09-delivery-and-presentation.md` | docs | C4.6 C4.7 | proposed |

### MS5 — showcase 2026-12-10, due 2026-12-11: "deployed, automated, shown"
Goal: GKE deployment with a scaling demo; CI/CD that deploys on merge with >= 70% coverage; retraining and promotion gated by thresholds; incremental ingest and rescoring with Q3-2026 claims; final evaluation; booth with public URL and QR code; 6-minute video, blog, peer review.

| Plan | File | Stage | Course | Status |
|---|---|---|---|---|
| M5-01 GKE deployment and scaling | `milestone5/01-gke-deployment-and-scaling.md` | mlops | C5.1 | proposed |
| M5-02 CI/CD and 70% coverage | `milestone5/02-cicd-and-coverage.md` | mlops | C5.2 | proposed |
| M5-03 ML workflow: retraining and promotion gates | `milestone5/03-ml-workflow-retrain-and-gates.md` | mlops | C5.3 | proposed |
| M5-04 Incremental ingest and rescoring | `milestone5/04-incremental-ingest-and-rescoring.md` | ingest/process | C5.3 | proposed |
| M5-05 Final evaluation (prospective set) and report | `milestone5/05-final-evaluation-and-report.md` | eval | (project) | proposed |
| M5-06 Showcase booth and public URL | `milestone5/06-showcase.md` | web/mlops | C5.8 | proposed |
| M5-07 Video, blog and peer review | `milestone5/07-video-blog-peer-review.md` | docs | C5.5 C5.6 C5.7 | proposed |
| M5-08 Release gate and final repository | `milestone5/08-release-gate-and-final-repo.md` | docs | C5.4 | proposed |

## 4. Critical path and dependencies

```mermaid
flowchart LR
  M204["M2-04 seed labels + kappa"] --> M205["M2-05 baselines measured"]
  M205 --> M302["M3-02 LoRA vs baselines"]
  M206["M2-06 resolver v0"] --> M301["M3-01 resolver v1 + label store"]
  M301 --> M304["M3-04 predictor v0 + conformal"]
  M302 --> M401["M4-01 grid + ablations"]
  M304 --> M402["M4-02 held-out evaluation (once)"]
  M401 --> M402
  M402 --> M403["M4-03 selection correction"]
  M402 --> M404["M4-04 trading test"]
  M402 --> M505["M5-05 final evaluation"]
  M201["M2-01 containers"] --> M303["M3-03 Vertex pipeline"]
  M202["M2-02 data versions"] --> M303
  M303q["M3-03.9 GPU quota request"] --> M302
  M304 --> M303
  M303 --> M503["M5-03 retrain + gates"]
  M207["M2-07 app skeleton"] --> M305["M3-05 API on Cloud Run"]
  M305 --> M405["M4-05 API v2"] --> M406["M4-06 frontend"]
  M405 --> M407["M4-07 CI + tests"] --> M502["M5-02 CI/CD"] --> M501["M5-01 GKE"]
  M504["M5-04 incremental ingest"] --> M505
  M501 --> M506["M5-06 booth"]
```

Critical path: seed labels (people-hours, cannot be parallelised past the number of annotators) -> baselines -> LoRA data -> LoRA runs (GPU quota lead time; the request is M3-03.9, filed on 2026-10-21) -> grid -> held-out evaluation -> final report.
Start now, because they have lead time: annotator recruitment (M2-04) and the TF questions (M2-08.1). Start on 2026-10-21: the GPU quota request (M3-03.9). Decide by 2026-10-27: D7, D6 and the MS3 cloud budget (D10). D9 was decided on 2026-10-08; see ADR-0001.

## 5. Scope tiers (what to cut first)

Every milestone index repeats these with task ids. Course minimum is what the course page asks for (graded by the TF); team extension is what the team's own proposals promise and the page does not ask; stretch is only if both are on time.

| Milestone | Course minimum (never cut) | Team extension (cut from the bottom first) | Stretch |
|---|---|---|---|
| MS2 | M2-01, M2-02, M2-03, M2-07, M2-08; a labelled set of at least 300 sentences (M2-04.1-.4, .6); rule baseline, FinBERT-FLS, **an adapted baseline**, experiment log and error analysis (M2-05) | M2-04 adjudication, kappa report and publication; M2-05 zero-shot LLM; M2-06 resolver v0 | clickable mock-up |
| MS3 | M3-03, M3-05, M3-06; one tracked Vertex training run; Cloud Logging; M3-04 minimum (a model whose predictions the API serves); the label-store split and schema (M3-01.6, .7) | M3-01 tiers, lineage, withdrawn detection and audit; M3-02 LoRA comparison with the baselines, M3-03.9 GPU quota request; M3-04 conformal intervals | multi-GPU; second base model; GPU-backed `/extract` |
| MS4 | M4-05, M4-06, M4-07, M4-08, M4-09 | M4-01 full grid; M4-02; M4-03 | M4-04 trading test |
| MS5 | M5-01, M5-02, M5-03 (code-change trigger), M5-06, M5-07, M5-08 | M5-04; M5-05; M5-03 new-data trigger | HPA autoscaling, canary rollout; extension goals in the team proposal |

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
| D1 | Which MS2 track are we? | non-RAG "vision/other" track (ingestion + baseline model) vs "LLM/RAG" track | non-RAG; confirm with the TF | 2026-10-10 | M2-05, M2-08 | |
| D2 | Data versioning | (a) run ids + manifests + `data_versions.yaml` only; (b) (a) plus DVC pointer files; (c) full DVC with remote | (a) | 2026-10-10 | M2-01, M2-02 | ADR-0002 |
| D3 | How the one-command run gets input without credentials | A: raw sample -> process (needs process changes); B: start from a processed sample, process container runs only in `full` profile | B | 2026-10-10 | M2-01 | ADR-0002 |
| D4 | Experiment tracker | W&B (team proposal, named by the course) vs another | W&B | 2026-10-27 | M3-03 | |
| D5 | LLM provider, model and spend cap for the zero-shot baseline (MS2) and distillation (MS3) | per provider; Vertex-hosted vs external API | a small cap for the 500-span baseline now; the distillation cap later; amounts set by the budget owner | 2026-10-12 / 2026-10-27 | M2-05, M3-02 | |
| D6 | Second metric family | gross margin (only 41 tier-3 sentences) vs capex vs direction-only (tier 2) gross margin | decide from the count study M3-01.10; lean capex as the second scored family and gross margin as tier-2 direction | 2026-10-27 | M3-01 | |
| D7 | Revenue-concept rule (`docs/STATUS.md` open decision 1) | keep literal rule; CHTR-only override; priority-guard | owner decides; until then the literal rule (suspect rows -> `indeterminate`) | 2026-10-27 | M3-01, any new `processed/` run id | |
| D8 | Base models and grid size | which 2 open 7-8B models; MS3 smoke runs vs MS4 full 36-run grid | choose in M3-02.1 on licence, vLLM support, Vertex availability; MS3 = smoke + 2-4 runs, MS4 = full grid | 2026-10-27 | M3-02, M4-01 | |
| D9 | Share the six `AUDIT_FILES` (privacy of the SEC User-Agent contact) | share after redaction; keep local | owner approved sharing the selected 58-file whitelist as-is in this private repository; future scripts must read the contact from the environment | 2026-10-08 | M2-01 (sample run and CI), M2-03 | ADR-0001 |
| D10 | Cloud budget and approvals | GCE VM (MS2), Vertex jobs (MS3-4), Cloud Run (MS3), GKE and public hosting (MS5) | one approval per line item, written in the work log entry; MS2 needs no cloud spend | Vertex 2026-10-27; GKE 2026-11-17 | M3-02, M3-03, M5-01 | ADR-0002 (MS2 part) |
| D11 | Serving stack and auth | Cloud Run (MS3) then GKE (MS5), vs GKE only; public vs IAM-protected API | Cloud Run then GKE (the course sequence); public read-only API; confirm with the TF | 2026-10-27 | M3-05, M5-01 | |
| D12 | Trading-strategy test | core (detailed proposal) vs extension goal (team proposal); needs prices and Fama-French factors = a new data source | go/no-go on 2026-11-17 after M4-02 is frozen; default no-go if M4-01/02 are late | 2026-11-17 | M4-04 | |
| D13 | How claims whose outcomes arrive after the M4-02 cut-off (mostly Q3-2026 targets guided in 2026) are reported | added to the held-out test vs a separate "prospective" set next to the 2025+ held-out test | separate prospective set (defined once in M5-04.7); never mixed into the M4-02 held-out score | 2026-11-17 | M4-02, M5-05 | |
| D14 | Re-ingest of earnings 8-Ks missed by the Item 2.02 rule (`docs/STATUS.md` caveat 2) | backfill the 7+ known misses; accept the gap and document | document the gap in MS2-MS4; decide the backfill before the first incremental ingest | 2026-11-10 | M5-04 | |
| D15 | Where new code lives | `src/selection/`, `src/backtest/`, `src/frontend/`, `deploy/`, `docs/evidence/` | as listed; same shape as `src/process/` | 2026-10-10 | all code plans | |
| D16 | Align proposal wording and the roadmap | universe wording, "Jev" token, MS contents, dates | the team edits `docs/requirements/` by agreement; plans follow `docs/plans/` until then | 2026-10-20 | none | |
| D17 | GCS prefixes for derived layers (label store, extractions, models and pointers, predictions, serving snapshot) | new top-level prefixes (`labels/`, `extractions/`, `models/`, `serving/`), each create-only and code-generated; one `derived/` prefix; inside `processed/` | separate top-level prefixes; changes the GCS layout in AGENTS.md and `docs/architecture.md` through an ADR | 2026-10-27 | M3-01, M3-02, M3-03, M3-04, M3-05, M4-01, M5-03 | |

## 8. How this roadmap differs from the proposals (so nobody is surprised)

| Topic | Proposals | This roadmap | Why |
|---|---|---|---|
| Milestone dates | "TBD" | course dates in section 2 | course pages |
| MS2 modelling | team: rule-based + zero-shot baselines, hand labels, revenue check; detailed: span extractor + first LoRA runs | team version (baselines and revenue check); LoRA moves to MS3 | 12 days; labels do not exist yet; the baseline must be measured first |
| MS3 | team: LoRA + remaining metrics + predictor + Vertex/W&B + Cloud Run; detailed: resolver + labeled history + predictor v0 | union of both | the course MS3 needs a working backend with training, pipeline, API |
| Full 36-run grid | detailed: MS4 | MS4, with smoke runs in MS3 | GPU quota and cost approval |
| Trading test | detailed: core at MS4; team: objective 6 and extension | MS4 stretch with a go/no-go (D12) | needs a new data source and the frozen held-out set |
| Serving | detailed: GKE; team: Cloud Run then GKE | Cloud Run (MS3), GKE (MS5) | the course requires both in that order |
| Data versioning | detailed: DVC; team: unspecified | D2 = identifiers and manifests in `data_versions.yaml`, no DVC (ADR-0002) | the course accepts any lightweight, documented version record |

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
| 2026-10-09 | M2-05 claimed by longtimenos and `in-progress`. Done: protocol (.1), schema v0 + draft ADR-0004 (.2), B0/B1 (.3), `extract` container built (.5). Partial: experiment log (.6). Waiting: scores, the adapted baseline (.7) and the error analysis (.8) need the M2-04 gold; B2 (.4) needs D5 | longtimenos (claude-code) |

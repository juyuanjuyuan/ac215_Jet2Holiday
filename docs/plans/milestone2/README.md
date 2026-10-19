# Milestone 2 — MLOps infrastructure (due Tue 2026-10-20, 10:00 PM ET)

Index of the MS2 plans. Roadmap: [`../README.md`](../README.md). Course page: https://harvard-iacs.github.io/2026-AC215/milestone2/ (fetched 2026-10-08; baseline wording rechecked 2026-10-09).
**Sync rule:** a change here and a change in the roadmap or in a plan file go in the same PR (AGENTS.md section 9).

Course goal: move from proposal to implementation: reproducible environments, containerized components composed into a pipeline that runs with **one command**, data-version tracking, a baseline,
and a working app skeleton informed by the MS1 mock-up. Submit on branch `milestone2` and paste the full commit hash into Canvas.
Project goal for MS2 (ADR-0005): pretrained LLM outcome baseline on structured claims, scored against actual XBRL results; LLM few-shot extraction with independent quality checks; one-command cached sample pipeline and app skeleton. The baseline uses inference/evaluation; course adaptation interpretation awaits TF.

M2-07 reads M2-09 cached numeric-baseline predictions and M2-06 XBRL actuals for a sample claim detail; missing results are shown with reasons. Its UI/backend fallback does not substitute for completed baseline scoring evidence.

## Which track are we?

The page distinguishes LLM/RAG workflows from other-modality ingestion/preprocessing plus baseline training/adaptation. In MS2, Claim Ledger uses LLM inference but is not a retrieval application. The retrieval-augmented explanation layer (M4-10, ADR-0008 proposed) starts in MS4 and does not change this MS2 track question. D1 remains open: M2-08.1 asks the TF which track applies and whether prompt/few-shot adaptation of an ordinary LLM outcome baseline meets C2.5. The workflow is defined by D1 and the outcome prediction protocol. If fitting is required, M2-09.6 supplies a small outcome regression contingency.

## Course requirements and where each is covered

| Id | Course requirement (page text, shortened) | Covered by | Evidence in the repo at submission |
|---|---|---|---|
| C2.1 | Virtual environment / VMs that support containers; clear setup documentation; screenshot of running instances | M2-03 | `docs/setup.md`, `docs/evidence/ms2/instances.png` |
| C2.2 | Each component containerized; Dockerfiles and build instructions; a `pyproject.toml` (uv) for each container; compose or scripts; run documentation; evidence it works end to end (logs plus a small sample input -> output artifact) | M2-01 (+ every stage plan for its own container) | `docs/pipeline.md`, `docs/evidence/ms2/run.log`, `docs/evidence/ms2/sample_trace.md` |
| C2.3 | The pipeline runs start to finish with one command (`docker compose up` or `make run`) | M2-01 | `Makefile`, `docker-compose.yml` |
| C2.4 | Basic data/version tracking; at minimum document which data version each container uses | M2-02 | `data_versions.yaml`, table in `docs/pipeline.md` |
| C2.5 | (Other-modalities track) robust ingestion/preprocessing; baseline training or adaptation scripts; documentation of datasets, key hyperparameters and model versions; experiment logs with early results and the planned next iteration | M2-09 outcome baseline (TF interpretation pending); M2-04/05/06 preprocessing and XBRL labels | outcome baseline log/scripts/config, extraction run record (`ext_doc_v1`; no human verification, ADR-0010 rejected), recorded TF answer; fitted outcome script only if required |
| C2.6 | Application mock-up/wireframe plus a minimal working app skeleton with basic UI and back-end interaction | M2-07 | `docs/design/wireframes/`, `src/api`, `src/frontend`, screenshot |
| C2.7 | All deliverables on branch `milestone2`; full commit hash on Canvas by 10:00 PM ET 2026-10-20 | M2-08 | branch `milestone2`, tag `ms2-submit` |
| C2.8 | 15-minute TF presentation with slides, then Q&A on slides and repo; every member answers for every part | M2-08 | `docs/slides/ms2.md` (outline), Q&A bank |

The page gives no rubric or point values for MS2: ask the TF (open item M2-08.1).

## Plans

| Plan | File | Stage | Owner | Internal due | Depends on | Status |
|---|---|---|---|---|---|---|
| M2-01 Containerize every pipeline component and run the pipeline with one command | [`01-containers-and-compose.md`](01-containers-and-compose.md) | mlops | juyuan | 2026-10-16 | M2-02 | in-progress |
| M2-02 Record the data version every container reads and writes | [`02-data-versioning.md`](02-data-versioning.md) | mlops | longtimenos | 2026-10-13 | — | done |
| M2-03 A local container environment, setup documentation and a screenshot of running containers | [`03-environment-and-setup.md`](03-environment-and-setup.md) | infra | juyuan | 2026-10-12 | — | done |
| M2-04 Extraction guideline and reviewed few-shot examples | [`04-extraction-examples-and-audit.md`](04-extraction-examples-and-audit.md) | annotate | longtimenos | 2026-10-14 | — | done |
| M2-05 LLM few-shot extraction and preprocessing quality | [`05-llm-few-shot-extraction.md`](05-llm-few-shot-extraction.md) | extract | longtimenos | 2026-10-16 | M2-04 | done |
| M2-06 Resolver v0 - check revenue guidance against first-reported XBRL | [`06-resolver-v0-revenue.md`](06-resolver-v0-revenue.md) | resolve | paranxia919 | 2026-10-16 | M2-05 | done |
| M2-07 Wireframes and a minimal working app (API plus static UI) over the sample data | [`07-app-skeleton.md`](07-app-skeleton.md) | api/web | emilyyyliuu | 2026-10-16 | M2-06, M2-09 | done |
| M2-08 MS2 submission, evidence pack, slides and Q&A preparation | [`08-delivery-and-presentation.md`](08-delivery-and-presentation.md) | docs | TBD | 2026-10-19 | M2-01, M2-02, M2-03, M2-05, M2-07, M2-09 | proposed |
| M2-09 Outcome prediction baselines - numeric baselines on development, a pretrained LLM on the held-out test | [`09-outcome-llm-baseline.md`](09-outcome-llm-baseline.md) | predict | ewu18 | 2026-10-16 | M2-05, M2-06 | in-progress |

## Proposed schedule (12 days; adjust at the audit meeting)

| Date | What must be true |
|---|---|
| Thu 10-08 | This docs PR open. Plans readable. |
| Fri 10-09 | Audit meeting: owners assigned, D1/D15 decided or defaulted (by Sat 10-10), annotators named, TF contacted (track, rubric, presentation slot, whether an ordinary LLM outcome baseline with scripted prompt/few-shot adaptation meets C2.5). D2, D3 and the MS2 part of D10 are decided in ADR-0002; D9 in ADR-0001. |
| Sat 10-10 - Tue 10-13 | Build in parallel: M2-01.1-.4, M2-02, M2-03, M2-04 pilot, M2-06.1-.3, M2-07 wireframes. Checkpoint Tue 10-13: Dockerfiles build on a real Docker host; sample slice exists; pilot kappa computed. |
| Wed 10-14 | Extraction examples/audit frozen; prompt baseline run (M2-05); resolver numerical labels and ordinary LLM outcome baseline started (M2-06/M2-09). TF adaptation answer recorded. |
| Fri 10-16 | Integration: `make run` green end to end on a clean clone. |
| Sat 10-17 | **Code freeze.** Only docs, screenshots and fixes for failures found by the cold run after this. |
| Sun 10-18 - Mon 10-19 | Cold run by someone who did not write the code; README; evidence; slides; every member reads the Q&A list. Mon 18:00 ET: tag `ms2-submit` on `milestone2`. |
| Tue 10-20 | Submit the full commit hash on Canvas by 12:00 ET (10 hours of buffer before the 10:00 PM deadline). |

The TF presentation is in the regular weekly TF meeting; the date is not on the course page: ask the TF (M2-08.1).

## Scope tiers (cut from the bottom)

| Tier | Tasks |
|---|---|
| Course evidence | M2-01/02/03/07/08; C2.5 via baseline scripts/settings/early results in M2-09 subject to TF answer. If required activate M2-09.6 outcome fitting |
| Project pipeline | M2-04 guideline and reviewed examples (`examples_v1`); M2-05 document-level few-shot extraction with a verifier call and schema v0; M2-06 XBRL labels; M2-09 numeric outcome baselines scored on development (the LLM outcome baseline is frozen and scored in M4-02) |
| Extensions | extra prompt variants; app polish |

Cut extensions before core data/label preparation. Report actual n and any missing submission evidence.

## Exit checklist (the commit hash is only submitted when all are true or the gap is written down)

- [ ] `milestone2` points at a commit on `main`'s history; nothing was committed directly to it; no force-push.
- [ ] On a clean clone, on a machine with only Docker and make: `make run` finishes; `docker compose ps` is healthy; the API answers `/health`; a sample output artifact exists. Output pasted into `docs/evidence/ms2/run.log` with the date and commit.
- [ ] Every container has a Dockerfile **built** (not just written), a `pyproject.toml` and `uv.lock`; image tags and build date recorded in `docs/pipeline.md`.
- [ ] `docs/pipeline.md` states the data version each container uses.
- [ ] Baseline table with n, confidence intervals, model versions, seeds, hyperparameters, cost; "next iteration" written.
- [ ] Prompt-example count and accessions stated; extraction reported with execution counts, schema validity and verifier-call counts only, with the statement that no person verified its output (ADR-0010 rejected). Outcome baseline predictions are scored against numerical XBRL actuals, not extraction annotations.
- [ ] D1/TF answer on prompt adaptation documented; C2.5 compliance is not assumed. If fitting required, M2-09.6 evidence exists or shortfall is stated.
- [ ] Tests: `uv run --project src/<stage> pytest tests/<stage> -q` for each stage; passed, failed and **skipped** counts quoted.
- [ ] `docs/STATUS.md` stage rows, `docs/architecture.md` contracts (proposition schema), ADRs for decided D-items, and this index are current.
- [ ] Known gaps are listed (what was not built, not run, not verified).
- [ ] Slides outline and Q&A list exist; every member has read the list.

## Audit status

| Item | State |
|---|---|
| Plans | M2-03 `done` 2026-10-10 (owner juyuan, audited by the owner 2026-10-09: follow; M2-03.5 cut); M2-01 is owned by juyuan and `in-progress` since 2026-10-10 (sample stack built and run; evidence re-captured 2026-10-18, M2-01.3 and M2-01.7 `done`, the extract image replays the committed sample; open: the clean-machine run M2-08.5, ingest/process, extract and the M2-07 app on real amd64); M2-02 `done` 2026-10-10 (owner longtimenos since 2026-10-09, handed over by juyuan; audited by the new owner: modify); M2-04 `done` 2026-10-17 (owner longtimenos; pilot, human verification, recall read and GCS publication cut by team decision, ADR-0010 rejected); M2-05 `done` 2026-10-17 (owner longtimenos; `ext_doc_v1` complete, PR 47; evaluation tasks cut with ADR-0010); M2-06 `done` 2026-10-17 (owner paranxia919); M2-09 `in-progress` since 2026-10-17 (owner ewu18, audited by the owner: follow; 0 development claims eligible for the current model's release-date rule, model open under D5); M2-07 `done` 2026-10-18 (owner emilyyyliuu; wireframes, API over the resolver output and the M2-09 baselines, static page, tests, `make run` evidence, PR 54); M2-08 `proposed`, no owner, not yet audited; ADR-0005 defines single-outcome scope |
| Decided | D2 (a), D3 = B, D10 for MS2 = no cloud spend: ADR-0002. D9: ADR-0001 |
| Decisions needed before building | D1, D15 (by 10-10); D5 (10-12, separate extraction and outcome baseline pilots); D7 (before any new processed run). D6 (by 10-27) — see roadmap section 7. |

# Milestone 2 — MLOps infrastructure (due Tue 2026-10-20, 10:00 PM ET)

Index of the MS2 plans. Roadmap: [`../README.md`](../README.md). Course page: https://harvard-iacs.github.io/2026-AC215/milestone2/ (fetched 2026-10-08).
**Sync rule:** a change here and a change in the roadmap or in a plan file go in the same PR (AGENTS.md section 9).

Course goal: move from proposal to implementation: reproducible environments, containerized components composed into a pipeline that runs with **one command**, data-version tracking, a baseline,
and a working app skeleton informed by the MS1 mock-up. Submit on branch `milestone2` and paste the full commit hash into Canvas.
Project goal for MS2 (team proposal): rule-based and zero-shot extraction baselines measured on 300-500 hand-labelled sentences, automatic check of revenue claims against XBRL, one-command containerized pipeline with data versioning, app skeleton.

## Which track are we?

The course splits MS2 into an LLM/RAG track (chunking, vector DB, retrieval example) and a "vision or other modalities" track (robust ingestion/preprocessing + a baseline model + experiment logs).
Claim Ledger fine-tunes an LLM but has no retrieval component, so these plans follow the **other-modalities track**. This is decision **D1** (roadmap section 7): confirm with the TF before building anything for the RAG track.

## Course requirements and where each is covered

| Id | Course requirement (page text, shortened) | Covered by | Evidence in the repo at submission |
|---|---|---|---|
| C2.1 | Virtual environment / VMs that support containers; clear setup documentation; screenshot of running instances | M2-03 | `docs/setup.md`, `docs/evidence/ms2/instances.png` |
| C2.2 | Each component containerized; Dockerfiles and build instructions; a `pyproject.toml` (uv) for each container; compose or scripts; run documentation; evidence it works end to end (logs plus a small sample input -> output artifact) | M2-01 (+ every stage plan for its own container) | `docs/pipeline.md`, `docs/evidence/ms2/run.log`, `docs/evidence/ms2/sample_trace.md` |
| C2.3 | The pipeline runs start to finish with one command (`docker compose up` or `make run`) | M2-01 | `Makefile`, `docker-compose.yml` |
| C2.4 | Basic data/version tracking; at minimum document which data version each container uses | M2-02 | `data_versions.yaml`, table in `docs/pipeline.md` |
| C2.5 | (Other-modalities track) robust ingestion/preprocessing; baseline training or adaptation scripts; documentation of datasets, key hyperparameters and model versions; experiment logs with early results and the planned next iteration | M2-04, M2-05, M2-06 (ingestion/preprocessing = existing `src/ingest`, `src/process`) | `docs/experiments/ms2-baselines.md`, `docs/evidence/ms2/annotation_report.md` |
| C2.6 | Application mock-up/wireframe plus a minimal working app skeleton with basic UI and back-end interaction | M2-07 | `docs/design/wireframes/`, `src/api`, `src/frontend`, screenshot |
| C2.7 | All deliverables on branch `milestone2`; full commit hash on Canvas by 10:00 PM ET 2026-10-20 | M2-08 | branch `milestone2`, tag `ms2-submit` |
| C2.8 | 15-minute TF presentation with slides, then Q&A on slides and repo; every member answers for every part | M2-08 | `docs/slides/ms2.md` (outline), Q&A bank |

The page gives no rubric or point values for MS2: ask the TF (open item M2-08.1).

## Plans

| Plan | File | Stage | Owner | Internal due | Depends on | Status |
|---|---|---|---|---|---|---|
| M2-01 Containers and one-command compose | [`01-containers-and-compose.md`](01-containers-and-compose.md) | mlops | TBD | 2026-10-16 | M2-02, D3, D9 | proposed |
| M2-02 Data versioning | [`02-data-versioning.md`](02-data-versioning.md) | mlops | TBD | 2026-10-13 | D2 | proposed |
| M2-03 Environment and setup | [`03-environment-and-setup.md`](03-environment-and-setup.md) | infra | TBD | 2026-10-12 | D10 | proposed |
| M2-04 Seed annotation | [`04-seed-annotation.md`](04-seed-annotation.md) | annotate | TBD | 2026-10-14 | | proposed |
| M2-05 Baseline extraction | [`05-baseline-extraction.md`](05-baseline-extraction.md) | extract | TBD | 2026-10-16 | M2-04, D1, D5 | proposed |
| M2-06 Resolver v0 (revenue) | [`06-resolver-v0-revenue.md`](06-resolver-v0-revenue.md) | resolve | TBD | 2026-10-16 | D6, D7 | proposed |
| M2-07 App skeleton and wireframes | [`07-app-skeleton.md`](07-app-skeleton.md) | api/web | TBD | 2026-10-16 | M2-06 (sample output) | proposed |
| M2-08 Delivery and presentation | [`08-delivery-and-presentation.md`](08-delivery-and-presentation.md) | docs | TBD | 2026-10-19 | M2-01, M2-02, M2-03, M2-05, M2-07 | proposed |

## Proposed schedule (12 days; adjust at the audit meeting)

| Date | What must be true |
|---|---|
| Thu 10-08 | This docs PR open. Plans readable. |
| Fri 10-09 | Audit meeting: owners assigned, D1/D2/D3/D15 decided or defaulted (by Sat 10-10), annotators named, TF contacted (track, rubric, presentation slot). GPU quota request filed (M2-03.5). D9 is already decided in ADR-0001. |
| Sat 10-10 - Tue 10-13 | Build in parallel: M2-01.1-.4, M2-02, M2-03, M2-04 pilot, M2-06.1-.3, M2-07 wireframes. Checkpoint Tue 10-13: Dockerfiles build on a real Docker host; sample slice exists; pilot kappa computed. |
| Wed 10-14 | Labels frozen (whatever count exists, at least 300 or the shortfall is stated). Baselines run (M2-05). |
| Fri 10-16 | Integration: `make run` green end to end on a clean clone; D6 count written; resolver audit done. |
| Sat 10-17 | **Code freeze.** Only docs, screenshots and fixes for failures found by the cold run after this. |
| Sun 10-18 - Mon 10-19 | Cold run by someone who did not write the code; README; evidence; slides; teach-back rehearsal. Mon 18:00 ET: tag `ms2-submit` on `milestone2`. |
| Tue 10-20 | Submit the full commit hash on Canvas by 12:00 ET (10 hours of buffer before the 10:00 PM deadline). |

The TF presentation is in the regular weekly TF meeting; the date is not on the course page: ask the TF (M2-08.1).

## Scope tiers (cut from the bottom)

| Tier | Tasks |
|---|---|
| Course minimum (never cut) | M2-01.1-.6, .8, .9 (with sample variant B at least); M2-02.1, .2, .6; M2-03.1, .3, .4; M2-05.1, .2, .3, .5, .6, .8 (at least the rule and FinBERT-FLS baselines on whatever labels exist); M2-07.1, .2, .3, .6; M2-08 |
| Project schedule | M2-04 (labels, probe, kappa); M2-05.4 zero-shot LLM and M2-05.7 adapted FinBERT-FLS; M2-06 resolver v0 and its audit; M2-01.4 sample variant A and .7 determinism; M2-02.3, .5, .7; M2-03.2, .5, .6, .7; M2-07.4, .5 |
| Stretch | DVC pointer files (M2-02.4); a GCE VM beyond one screenshot (M2-03.3 option B); a clickable HTML mock-up |

Start now because of lead time, even though they are not course minimum: the GPU quota request (M2-03.5), annotator scheduling (M2-04.6), the TF questions (M2-08.1).
If time runs out, cut in this order: stretch, then M2-06.6 (audit size 40 -> 20), then M2-05.4 (LLM baseline), then sample variant A -> B (D3).

## Exit checklist (the commit hash is only submitted when all are true or the gap is written down)

- [ ] `milestone2` points at a commit on `main`'s history; nothing was committed directly to it; no force-push.
- [ ] On a clean clone, on a machine with only Docker and make: `make run` finishes; `docker compose ps` is healthy; the API answers `/health`; a sample output artifact exists. Output pasted into `docs/evidence/ms2/run.log` with the date and commit.
- [ ] Every container has a Dockerfile **built** (not just written), a `pyproject.toml` and `uv.lock`; image tags and build date recorded in `docs/pipeline.md`.
- [ ] `docs/pipeline.md` states the data version each container uses.
- [ ] Baseline table with n, confidence intervals, model versions, seeds, hyperparameters, cost; "next iteration" written.
- [ ] Kappa reported with the count of labelled spans; sampling caveat stated.
- [ ] Tests: `uv run --project src/<stage> pytest tests/<stage> -q` for each stage; passed, failed and **skipped** counts quoted.
- [ ] `docs/STATUS.md` stage rows, `docs/architecture.md` contracts (proposition schema), ADRs for decided D-items, and this index are current.
- [ ] Known gaps are listed (what was not built, not run, not verified).
- [ ] Slides outline and Q&A bank exist; every member has done the teach-back.

## Audit status

| Item | State |
|---|---|
| All eight plans | `proposed`, not yet audited |
| Decisions needed before building | D1, D2, D3, D15 (by 10-10); D5 (10-12); D6 (10-16) — see roadmap section 7. D9 is decided in ADR-0001; selected inputs are proposed in PR #4. |

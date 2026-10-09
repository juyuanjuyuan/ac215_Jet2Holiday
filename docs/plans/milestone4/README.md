# Milestone 4 — design and development (due Tue 2026-12-01, 10:00 PM ET)

Index of the MS4 plans. Roadmap: [`../README.md`](../README.md). Course page: https://harvard-iacs.github.io/2026-AC215/milestone4/ (fetched 2026-10-08).
**Sync rule:** a change here and a change in the roadmap or in a plan file go in the same PR (AGENTS.md section 9).

Course goal: a user-facing application that integrates every earlier component, backed by a CI pipeline and an automated test suite, and **deployment-ready** for MS5, which the page defines as: (1) all services run with a single command, (2) the frontend interacts with the backend locally, (3) no manual configuration is needed to start. Full cloud deployment, scaling and deploy-on-merge are out of scope until MS5.
Project goal for MS4: React frontend with the five screens; CI on GitHub Actions with at least 50% coverage on API/backend; the full LoRA grid and ablations; the one-time evaluation on claims issued from 2025; selection-bias correction; trading test (a stretch, decision D12).

## Course requirements and where each is covered

| Id | Course requirement (page text, shortened) | Covered by | Evidence at submission |
|---|---|---|---|
| C4.1 | Application design document: UI mockups / wireframes (MS1/MS2 screenshots and primary flows), solution architecture, technical architecture, data flow diagram (ingestion to frontend), sequence diagram for a primary flow, API contract summary, code organization with frontend / backend / data science separated | M4-08 (inputs from M4-05, M4-06) | `docs/design/application-design.md` |
| C4.2 | Extend the API; a user-facing frontend that connects to it and runs locally for end-to-end interaction with the model; clean desktop layout; loading indicators; visible error and empty states; screenshot or short demo; frontend containerized with the API and earlier services; reachable at a documented URL (example `http://localhost:3000`, API `http://localhost:9000`) | M4-05, M4-06 | screenshots, README |
| C4.3 | CI on GitHub Actions (or similar): build, lint (for example ESLint, Flake8) and test on every commit or pull request; no continuous deployment yet | M4-07 | `.github/workflows/ci.yml`, a green run |
| C4.4 | Unit, integration and system tests for the APIs and the frontend, run in CI with results reported; coverage reports in CI; **at least 50%** for API and backend code (frontend and notebooks encouraged, not required) | M4-07 (tests are written in M4-05, M4-06 and by each stage) | coverage report from CI |
| C4.5 | Test documentation: strategy, implemented tests, tools (for example PyTest), how to run and reproduce locally | M4-07 | `docs/testing.md` |
| C4.6 | Deployment-ready: single command; frontend talks to backend locally; no manual configuration | M4-09 (relies on M2-01 compose, M4-05, M4-06) | cold-run transcript |
| C4.7 | Branch `milestone4`; hash on Canvas by 10:00 PM ET on 2026-12-01; 15-minute TF presentation and Q&A; shared accountability | M4-09 | branch, tag `ms4-submit` |

The course's interface examples for LLM teams (chat) and vision teams (upload) do not fit a ledger application. The plans treat the "Live claim" screen (a user enters or selects a forward-looking claim and the model returns an interval and a probability) as the model-interaction requirement; confirm with the TF (M4-09.1).
No rubric is published for MS4: ask the TF.

## Plans

| Plan | File | Stage | Owner | Internal due | Depends on | Status |
|---|---|---|---|---|---|---|
| M4-01 LoRA grid and ablations | [`01-lora-grid-and-ablations.md`](01-lora-grid-and-ablations.md) | extract | TBD | 2026-11-23 | M3-02, M3-03, D8, D10 | proposed |
| M4-02 Held-out evaluation | [`02-heldout-evaluation.md`](02-heldout-evaluation.md) | eval | TBD | 2026-11-25 | M4-01, M3-04, M3-01, D13 | proposed |
| M4-03 Selection correction | [`03-selection-correction.md`](03-selection-correction.md) | selection | TBD | 2026-11-27 | M3-01, M3-02 | proposed |
| M4-04 Trading-strategy test | [`04-trading-backtest.md`](04-trading-backtest.md) | eval | TBD | 2026-11-28 | M4-02, D12 | proposed |
| M4-05 API v2 and contract | [`05-api-v2-and-contract.md`](05-api-v2-and-contract.md) | api | TBD | 2026-11-17 (contract), 2026-11-24 (impl) | M3-05, M3-04 | proposed |
| M4-06 Frontend | [`06-frontend.md`](06-frontend.md) | web | TBD | 2026-11-26 | M4-05 | proposed |
| M4-07 CI and automated testing | [`07-ci-and-testing.md`](07-ci-and-testing.md) | mlops | TBD | 2026-11-16 (CI), 2026-11-27 (tests) | M2-01 | proposed |
| M4-08 Application design document | [`08-design-document.md`](08-design-document.md) | docs | TBD | 2026-11-28 | M4-05, M4-06 | proposed |
| M4-09 Delivery, deployment-readiness and presentation | [`09-delivery-and-presentation.md`](09-delivery-and-presentation.md) | docs | TBD | 2026-11-30 | M4-05, M4-06, M4-07, M4-08 | proposed |

## Proposed schedule (19 days after the MS3 deadline; US Thanksgiving is Thu 2026-11-26)

| Date | What must be true |
|---|---|
| Fri 11-13 | MS3 retrospective; audit the MS4 plans; assign owners. |
| Sat 11-14 - Tue 11-17 | CI skeleton (lint + unit tests on every PR) running by Mon 11-16. **API v2 contract frozen Tue 11-17.** D12 (trading go / no-go) and D13 (prospective set) decided Tue 11-17. GPU approval for the grid. Incremental-ingest window opens after most Q3 10-Qs are filed (M5-04). |
| Wed 11-18 - Sun 11-22 | Grid runs on Vertex. Frontend scaffold and screens 1-3. Selection-correction paths 1 and 3 on development data. |
| Mon 11-23 - Wed 11-25 | **Freeze grid candidates Mon 11-23 noon** (the selection rule and criteria were written in M4-01.1 before the runs). Held-out evaluation executed once on Tue 11-24 / Wed 11-25 (M4-02). |
| Thu 11-26 - Fri 11-27 | Thanksgiving: plan no critical work. Tests and docs that need no one else. |
| **Sat 11-28** | **Code freeze.** Design document complete. |
| Sun 11-29 - Mon 11-30 | Cold run, coverage proof from CI, README, slides, teach-back. Tag `ms4-submit` on `milestone4` on 11-30. |
| Tue 12-01 | Submit the hash by 12:00 ET. |

## Scope tiers (cut from the bottom)

| Tier | Tasks |
|---|---|
| Course minimum (never cut) | M4-05; M4-06 (at least the ledger, claim detail and live claim screens, with loading / empty / error states); M4-07; M4-08; M4-09 |
| Team extension (the team's own proposal; the course page does not ask) | M4-01 (grid or the reduced grid); M4-02; M4-03; M4-06 calibration and ladder screens |
| Stretch | M4-04 trading test; M4-01.7 text-aware predictor variant; mobile responsiveness |

Cut order: M4-04, then M4-01.7, then shrink the grid (36 -> 12 runs; the protocol stays the same and the report says so), then M4-03 IPW (keep the ladder and the bounds).
Rule that never bends: the held-out test is touched once per frozen candidate, only in M4-02, after the freeze.

## Exit checklist

- [ ] `milestone4` is a snapshot of a `main` commit; tag `ms4-submit`.
- [ ] CI: a green run on the submitted commit with build, lint, unit, integration and system tests; coverage >= 50% on the API/backend set defined in `docs/testing.md`; link to the run in the evidence folder.
- [ ] `docker compose up` (or `make run`) on a clean clone starts every service with no manual configuration; the frontend is at the documented URL and talks to the API; transcript recorded.
- [ ] Frontend has loading, empty and error states; desktop layout checked; screenshot or recording in `docs/evidence/ms4/`.
- [ ] Application design document has all seven parts and matches the code (checked by someone who did not write it).
- [ ] (Team extension, if M4-02 ran) Held-out evaluation: frozen candidates listed with hashes; the protocol file is older than the access log entry; every variant tried is reported; sample sizes and intervals shown.
- [ ] (Team extension, if M4-03 ran) Selection-correction results shown side by side: naive, tier gradient, IPW (with its assumption), bounds.
- [ ] `docs/testing.md` states how to run every test locally and which modules have no tests.
- [ ] ADRs for D12, D13 and the API contract v2; `docs/STATUS.md` current; known gaps written.

## Audit status

| Item | State |
|---|---|
| All nine plans | `proposed`, not yet audited |
| Decisions needed before building | D12, D13 (11-17); D8 grid size (already due 10-27); D10 GPU approval for the grid |

# Milestone 4 — design and development (due Tue 2026-12-01, 10:00 PM ET)

Index of the MS4 plans. Roadmap: [`../README.md`](../README.md). Course page: https://harvard-iacs.github.io/2026-AC215/milestone4/ (fetched 2026-10-08).
**Sync rule:** a change here and a change in the roadmap or in a plan file go in the same PR (AGENTS.md section 9).

Course goal: a user-facing application that integrates every earlier component, backed by a CI pipeline and an automated test suite, and **deployment-ready** for MS5, which the page defines as: (1) all services run with a single command, (2) the frontend interacts with the backend locally, (3) no manual configuration is needed to start. Full cloud deployment, scaling and deploy-on-merge are out of scope until MS5.
Project goal for MS4: React frontend with the five screens; CI on GitHub Actions with at least 50% coverage on API/backend; outcome predictor experiments, feature/calibration ablations and candidate freeze; the one-time evaluation on claims issued from 2025; selection-bias correction; trading test (project work, D12 go, ADR-0031); an LLM + RAG explanation of every probability the app shows (the standard goal added on 2026-10-15, M4-10, [ADR-0008](../../decisions/ADR-0008-explanation-and-recommendation-goals.md) accepted 2026-11-12; D19 deferred on 2026-11-12, so the template explanation is the MS4 fallback).

M4-05/06 expose and display numerical forecasts with units/periods and separate later XBRL actuals; M4-07 tests this flow using cached LLM responses and a tiny trained predictor; M4-08 diagrams claim/history inputs separately from outcome labels. Extraction is inference-only preprocessing in each detailed plan (ADR-0005). M4-10 explains each served probability with a pretrained LLM over point-in-time retrieval. Code copies the number, so the LLM never changes it. M4-05.9 serves the explanation and M4-06.10 shows it.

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
| M4-01 Outcome predictor experiments, ablations and candidate freeze | [`01-outcome-experiments-and-ablations.md`](01-outcome-experiments-and-ablations.md) | predict | ewu18 | 2026-11-23 | M3-01, M3-03, M3-04, M4-14 | in-progress |
| M4-02 Held-out outcome evaluation with frozen pipeline versions | [`02-heldout-evaluation.md`](02-heldout-evaluation.md) | eval | juyuanjuyuan | 2026-11-25 | M4-01, M3-04, M3-01 | in-progress |
| M4-03 Selection-bias correction - resolvability ladder, inverse probability weighting and assumption-free bounds | [`03-selection-correction.md`](03-selection-correction.md) | selection | emilyyyliuu | 2026-11-27 | M3-01, M3-02, M4-12, M4-13 | proposed |
| M4-04 Trading-strategy test - does the predicted probability add information beyond prices (go / no-go) | [`04-trading-backtest.md`](04-trading-backtest.md) | eval | juyuanjuyuan | 2026-11-28 | M4-02 | in-progress |
| M4-05 API v2 - the data every screen needs, a frozen contract and contract tests | [`05-api-v2-and-contract.md`](05-api-v2-and-contract.md) | api | ewu18 | 2026-11-24 | M3-05, M3-04, M4-10, M4-11, M4-12, M4-13 | in-progress |
| M4-06 React frontend with the five screens, usable states and its own tests | [`06-frontend.md`](06-frontend.md) | web | emilyyyliuu | 2026-11-26 | M4-05 | proposed |
| M4-07 GitHub Actions CI (build, lint, test, coverage) and the automated test suite with its documentation | [`07-ci-and-testing.md`](07-ci-and-testing.md) | mlops | juyuanjuyuan | 2026-11-27 | M2-01 | in-progress |
| M4-08 Application design document (the seven parts the course asks for), verified against the code | [`08-design-document.md`](08-design-document.md) | docs | ewu18 | 2026-11-28 | M4-05, M4-06 | proposed |
| M4-09 MS4 deployment-readiness check, README, submission and TF presentation | [`09-delivery-and-presentation.md`](09-delivery-and-presentation.md) | docs | team | 2026-11-30 | M4-05, M4-06, M4-07, M4-08 | proposed |
| M4-10 Explain each predicted probability with a retrieval-augmented LLM, grounded in point-in-time sources and cited | [`10-probability-explanation-rag.md`](10-probability-explanation-rag.md) | predict | paranxia919 | 2026-11-23 | M3-01, M3-02, M3-04 | proposed |
| M4-11 Dynamic probability - update each open claim's probability as new point-in-time information arrives | [`11-dynamic-probability.md`](11-dynamic-probability.md) | predict | longtimenos | 2026-11-23 | M3-01, M3-04 | in-progress |
| M4-12 Non-GAAP claims verified from the company's own earnings release (ADR-0032 steps 1-2) | [`12-nongaap-company-release.md`](12-nongaap-company-release.md) | resolve | paranxia919 | 2026-11-23 | M3-01, M3-02 | in-progress |
| M4-13 Non-numeric claims verified from later SEC filing text, then public web sources (ADR-0032 steps 3-4) | [`13-non-numeric-claims.md`](13-non-numeric-claims.md) | resolve | longtimenos | 2026-11-26 | M3-01, M3-02 | in-progress |
| M4-14 Capex as the third scored family, and the bundled processed run it needs | [`14-capex-and-processed-run.md`](14-capex-and-processed-run.md) | resolve | ewu18 | 2026-11-20 | M3-01 | done |
| M4-15 Outcome predictor for every scored metric family (gross margin, capex, non-GAAP, non-numeric, directional) | [`15-multi-family-predictor.md`](15-multi-family-predictor.md) | predict | longtimenos | 2026-11-27 | M4-11, M4-12, M4-13, M4-14 | in-progress |

## Proposed schedule (19 days after the MS3 deadline; US Thanksgiving is Thu 2026-11-26)

| Date | What must be true |
|---|---|
| Fri 11-13 | MS3 retrospective; audit the MS4 plans; assign owners. |
| Sat 11-14 - Tue 11-17 | CI skeleton (lint + unit tests on every PR) running by Mon 11-16. D19 deferred (2026-11-12): M4-10 waits. **API v2 contract frozen Tue 11-17**; explanation fields only if D19 is decided by then. D12 and D13 decided 2026-11-12 (ADR-0031, ADR-0036). LLM API calls capped at USD 100 in MS4 and cloud experiment jobs at USD 10 (ADR-0039). Incremental-ingest window opens after most Q3 10-Qs are filed (M5-04). |
| Wed 11-18 - Sun 11-22 | Outcome predictor experiments on development folds. Frontend scaffold and screens 1-3. Selection-correction paths 1 and 3 on development data. Explanations generated and audited on development claims (M4-10.5/.6). |
| Mon 11-23 - Wed 11-25 | **Freeze outcome predictors and preprocessing configurations Mon 11-23 noon** (the selection rule and criteria were written in M4-01.1 before the runs). Held-out evaluation executed once on Tue 11-24 / Wed 11-25 (M4-02). Explainer configuration frozen with the predictors on 11-23; explanations for claims issued from 2025 are generated only after M4-02 has run (M4-10.7). |
| Thu 11-26 - Fri 11-27 | Thanksgiving: plan no critical work. Tests and docs that need no one else. |
| **Sat 11-28** | **Code freeze.** Design document complete. |
| Sun 11-29 - Mon 11-30 | Cold run, coverage proof from CI, README, slides, teach-back. Tag `ms4-submit` on `milestone4` on 11-30. |
| Tue 12-01 | Submit the hash by 12:00 ET. |

## Scope tiers (cut from the bottom)

| Tier | Tasks |
|---|---|
| Course minimum | M4-05/06/07/08/09 (app, API, tests, design and readiness) |
| Project work | M4-01 outcome experiments/freeze; M4-11 dynamic probability; M4-12 non-GAAP verdicts from the company release and M4-13 non-numeric verdicts (ADR-0032); M4-14 capex verdicts and the bundled processed run (ADR-0029, ADR-0030); M4-15 the predictor for every scored family, outside the freeze (ADR-0043, accepted 2026-11-23); M4-04 trading test (D12 go, ADR-0031); M4-02 held-out outcome evaluation plus the automated checks of the preprocessing and the resolver; M4-03 selection analysis; calibration/ladder screens; M4-10 cached explanations of every served probability, with automated checks and the development audit (standard goal) |
| Stretch | additional predeclared outcome variants; mobile polish; M4-10.8 on-request explanations for user-entered claims |

Cut trading and extra variants first, then on-request explanations (cached explanations stay; if the LLM path is late, the template explanation ships for MS4 and LLM + RAG moves to MS5), then expensive selection analysis while retaining descriptive coverage/bounds. No 36/12-run extractor grid or extractor-trained text backbone remains. Held-out is accessed only after freeze, once per frozen candidate through M4-02.

## Exit checklist

- [ ] `milestone4` is a snapshot of a `main` commit; tag `ms4-submit`.
- [ ] CI: a green run on the submitted commit with build, lint, unit, integration and system tests; coverage >= 50% on the API/backend set defined in `docs/testing.md`; link to the run in the evidence folder.
- [ ] `docker compose up` (or `make run`) on a clean clone starts every service with no manual configuration; the frontend is at the documented URL and talks to the API; transcript recorded.
- [ ] Frontend has loading, empty and error states; desktop layout checked; screenshot or recording in `docs/evidence/ms4/`.
- [ ] Application design document has all seven parts and matches the code (checked by someone who did not write it).
- [ ] (Team extension, if M4-02 ran) Held-out evaluation: frozen candidates listed with hashes; the protocol file is older than the access log entry; every variant tried is reported; sample sizes and intervals shown.
- [ ] (Team extension, if M4-03 ran) Selection-correction results shown side by side: naive, tier gradient, IPW (with its assumption), bounds.
- [ ] `docs/testing.md` states how to run every test locally and which modules have no tests.
- [ ] Explanations (M4-10): every served probability has a cached explanation or a visibly labelled template explanation; the number shown is the predictor's; automated check rates and the development human audit are in `docs/experiments/ms4-explanations.md`; no explanation of a 2025+ claim predates the M4-02 access-log entry.
- [ ] ADRs for D12 (ADR-0031), D13 (ADR-0036) and the API contract v2; D19's state written (deferred 2026-11-12, or its ADR); `docs/STATUS.md` current; known gaps written.

## Audit status

| Item | State |
|---|---|
| All ten plans | `proposed`, not yet audited (M4-10 added 2026-10-15) |
| Decisions needed before building | decided 2026-11-12: D12 (ADR-0031), D13 (ADR-0036), D5 USD 100 for LLM API calls in MS4 and D10 USD 10 for cloud experiment jobs (ADR-0039); D19 deferred 2026-11-12; D8 fixed in MS3 (ADR-0028, 2026-11-11) |

# Milestone 5 — deployment and final delivery (showcase Thu 2026-12-10; due Fri 2026-12-11, 10:00 PM ET)

Index of the MS5 plans. Roadmap: [`../README.md`](../README.md). Course page: https://harvard-iacs.github.io/2026-AC215/milestone5/ (fetched 2026-10-08).
**Sync rule:** a change here and a change in the roadmap or in a plan file go in the same PR (AGENTS.md section 9).

Course goal: production-ready deployment on Kubernetes and public communication of results through a live showcase. Late submissions are not accepted. Submit through the course portal: the GitHub repository link (`main`), the video file, the blog post link and the self / peer review forms.
Project goal for MS5 (team proposal): final evaluation adding Q3-2026 claims that resolved during the semester; GKE with CI/CD that deploys on merge (>= 70% coverage); scheduled retraining that ships a new model only if it beats the current one; video, blog, showcase. Explanations of served probabilities (the standard goal, M4-10) are regenerated for rescored claims and shown in the demo.
Ultimate goal (stretch, added 2026-10-15, [ADR-0008](../../decisions/ADR-0008-explanation-and-recommendation-goals.md) accepted 2026-11-12): M5-09 is an LLM fine-tuned to turn the predicted probability, the company's stock data up to `t0` and macro data published by `t0` into an investment recommendation, with labels from returns after the target period. It is not required by 2026-12-11 and may continue after the course. D20 is decided (a), ADR-0037: it is a research statistic, never shown as advice (AGENTS.md section 5). D23 is decided (ADR-0038); there is no fine-tuning for now (D22, ADR-0040). Raw macro acquisition has separate D21 approval.

Macro acquisition follows the owner-selected 22-indicator original-provider table ([ADR-0009](../../decisions/ADR-0009-first-tier-macro-acquisition.md), D21; M5-09.2 has completion links). Other 5 first-tier indicators deferred. Revised-value features: D23 decided (ADR-0038): the latest vintage available at t0, from the Philadelphia Fed real-time data set (an approved source); the 22 indicators' historical vintages are incomplete. M5-09 has no fine-tuning for now (D22, ADR-0040). Publication dates govern alignment, including revisions and daily series.

M5-01/02 deploy and test numerical outcome serving with versioned claims and cached LLM inference; M5-03 alone retrains the outcome model. M5-06 demonstrates a forecast against a separate later XBRL actual and uses frozen caches/artifacts for the offline fallback (ADR-0005).

## Grading weights (course page)

| Component | Points | Where the plans put the effort |
|---|---|---|
| GitHub repository | 10 (about 38%): technical depth, final code quality, 70% test coverage, ML workflow validation, coding style, repository structure | M5-01, M5-02, M5-03, M5-08 (+ M5-04, M5-05 for depth) |
| Video presentation | 7 (about 27%): clarity, technical depth, demo quality, challenges and solutions | M5-07 |
| Blog post | 4 (about 15%): writing quality, accessibility, visuals, value | M5-07 |
| Showcase | 5 (about 19%): live demo, booth presentation, visitor engagement, clarity; Best of Show on innovation and impact, technical complexity and robustness, clarity of presentation | M5-06 |

## Course requirements and where each is covered

| Id | Course requirement (page text, shortened) | Covered by | Evidence at submission |
|---|---|---|---|
| C5.1 | Deploy to a Kubernetes cluster; demonstrate scaling by manually increasing and decreasing load or replica counts; document commands with screenshots or logs | M5-01 | `docs/deployment.md`, `docs/evidence/ms5/scaling/` |
| C5.2 | GitHub Actions: unit tests across every container; integration tests against the exposed API on every pull request; deploy to the cluster when changes merge to `main`; at least 70% line coverage for API and backend code; document which functions and modules lack tests | M5-02 | workflow runs, `docs/testing-gaps.md` |
| C5.3 | ML workflow: preprocessing, training and evaluation in the pipeline; automated retraining and deployment from new data or code updates; models validated against performance thresholds so only qualifying models deploy; thresholds defined and documented with values | M5-03 (+ M5-04 for new data) | pipeline runs showing one promotion and one rejection, ADR with thresholds |
| C5.4 | Repository: well-structured, modular; README with prerequisites and setup, deployment instructions, usage with examples, known issues and limitations; submit `main` | M5-08 | root `README.md`, tag `v1.0-final` |
| C5.5 | 6-minute video: problem and solution, technical architecture and key components, live demo, challenges and solutions; MP4, at least 720p | M5-07 | the MP4 |
| C5.6 | Blog post of 600-800 words on Medium for a general audience: problem, solution, technical approach, impact; visuals | M5-07 | the link |
| C5.7 | Self and peer review forms | M5-07 | submitted forms |
| C5.8 | Showcase: 1-hour booth; fully functional app hosted on GCP or AWS with a public URL; QR code; teams bring any equipment beyond the monitor | M5-06 | URL, QR, booth kit checklist |

## Plans

| Plan | File | Stage | Owner | Internal due | Depends on | Status |
|---|---|---|---|---|---|---|
| M5-01 Deploy the application on GKE, document the commands, and demonstrate manual scaling | [`01-gke-deployment-and-scaling.md`](01-gke-deployment-and-scaling.md) | mlops | TBD | 2026-12-04 | M4-07, M4-09 | proposed |
| M5-02 CI/CD - tests on every container and PR, 70% coverage, deploy to GKE on merge to main | [`02-cicd-and-coverage.md`](02-cicd-and-coverage.md) | mlops | TBD | 2026-12-04 | M4-07, M5-01 | proposed |
| M5-03 ML workflow - automated retraining and a promotion gate so only qualifying models deploy | [`03-ml-workflow-retrain-and-gates.md`](03-ml-workflow-retrain-and-gates.md) | mlops | longtimenos | 2026-12-04 | M3-03, M5-02, M5-04 | in-progress |
| M5-04 Incremental ingest of new filings, a new processed run, extraction of new filings only, resolution and rescoring | [`04-incremental-ingest-and-rescoring.md`](04-incremental-ingest-and-rescoring.md) | ingest/process | longtimenos | 2026-12-04 | M3-01, M3-02, M3-03 | in-progress |
| M5-05 Final evaluation on the prospective set, and the final report that every other deliverable quotes | [`05-final-evaluation-and-report.md`](05-final-evaluation-and-report.md) | eval | TBD | 2026-12-06 | M4-02, M4-03, M5-04 | proposed |
| M5-06 Showcase booth - public URL, QR code, demo script, fallbacks and rehearsals | [`06-showcase.md`](06-showcase.md) | web/mlops | TBD | 2026-12-09 | M5-01, M5-05 | proposed |
| M5-07 Six-minute video, 600-800 word Medium post, self and peer review forms, and the submission package | [`07-video-blog-peer-review.md`](07-video-blog-peer-review.md) | docs | TBD | 2026-12-09 | M5-05, M5-06 | proposed |
| M5-08 Release gate, final README, repository hygiene and teardown plan | [`08-release-gate-and-final-repo.md`](08-release-gate-and-final-repo.md) | docs | TBD | 2026-12-09 | M5-01, M5-02, M5-03, M5-04, M5-05, M5-06, M5-07 | proposed |
| M5-09 Ultimate goal (stretch) - an LLM fine-tuned to turn the predicted probability, point-in-time stock data and macro data into an investment recommendation | [`09-investment-recommendation-llm-stretch.md`](09-investment-recommendation-llm-stretch.md) | predict | TBD | 2026-12-09 | M3-04, M4-02 | proposed |

## Proposed schedule (it overlaps MS4 on purpose)

| Date | What must be true |
|---|---|
| Tue 11-17 | Audit the MS5 plans (D12 and D13 decided 2026-11-12, ADR-0031 and ADR-0036). **D11 for MS5 decided; the D10 GKE cap set when M5-01 needs the cluster** (rule decided 2026-11-12, ADR-0039; cluster creation has lead time; D11 for MS3 decided 2026-11-07, ADR-0024: public read-only; re-confirm it with the TF for GKE and the showcase). D14 decided 2026-10-25 (backfill, ADR-0018). D20 decided 2026-11-12 (ADR-0037, research statistics only); D21 original-source acquisition approved for 22 indicators; D22 decided 2026-11-12 (ADR-0040: no fine-tuning for now); D23 decided 2026-11-12 (ADR-0038). |
| Mon 11-16 - Fri 11-20 | **First incremental ingest** after most Q3 10-Qs are filed (M5-04.2); new `processed/` run; fixed-version LLM few-shot extraction on new filings, with separate inference cap and cached outputs. GKE cluster and manifests started (M5-01.1-.2) if MS4 is on track. |
| Wed 12-02 | MS4 retrospective. Test the public HTTPS URL and certificate on GKE (M5-01.4): this is where unknowns hide. |
| Thu 12-03 | CI/CD deploy-on-merge proven by a merge (M5-02.6). |
| **Fri 12-04, 12:00 ET** | **Data cut-off.** Final incremental ingest and rescoring. Promotion thresholds were fixed earlier (M5-03.1); one promotion and one rejection demonstrated. |
| Sat 12-05 - Sun 12-06 | Final evaluation on the increment (M5-05), final report and the single table of numbers used everywhere else. Scaling demo evidence collected. |
| **Mon 12-07** | **Code freeze.** Release gate run (M5-08.3). Video script and blog draft ready. |
| Tue 12-08 | Video recorded. Booth rehearsal 1. |
| Wed 12-09 | Cold run on a clean cluster / machine. Video and blog final. Booth rehearsal 2. QR codes tested on phones. Forms completed. Upload test of the submission files. |
| **Thu 12-10** | Showcase (1-hour slot; confirm the time). Scale up before, scale down after. |
| Fri 12-11 | Submit by 12:00 ET (deadline 10:00 PM ET, no late submissions). |

## Scope tiers (cut from the bottom)

| Tier | Tasks |
|---|---|
| Course minimum (never cut) | M5-01.1-.5, .8; M5-02.1, .2, .3, .4, .6; M5-03.1-.4, .6, .7 (thresholds documented; a promotion and a rejection demonstrated; a promoted model reaches the API; the code-change trigger .3 is the course's "code updates"); M5-06 (public URL, QR code, booth kit, fallbacks); M5-07; M5-08 |
| Team extension (the team's own proposal; the course page does not ask) | M5-04 (incremental ingest, rescoring, prospective set); M5-05 (final evaluation, report); M5-03 new-data trigger (.5) |
| Stretch | M5-09 ultimate goal (recommendation LLM; may continue after the course); HPA autoscaling demonstration; canary rollout; a daily scheduler in production; other extension goals of the team proposal (not planned) |

Cut order: stretch (M5-09 first), then the scheduled trigger (manual `workflow_dispatch` is enough for the course), then the prospective-set evaluation (report the held-out result of M4-02 and explain), then the final-report polish; never the release gate, the video, the blog or the booth.
Rule that never bends: the held-out data is not used to choose or tune anything; every promotion decision uses development folds only.

## Exit checklist

- [ ] `main` is green in CI, protected, and tagged `v1.0-final`; README has prerequisites and setup, deployment, usage with examples, known issues and limitations.
- [ ] A merge to `main` deployed to GKE through GitHub Actions, shown by the run link and by `/v1/version` returning the merged commit.
- [ ] Integration tests ran against the exposed API on a pull request; coverage >= 70% on the gated set; `docs/testing-gaps.md` lists what is untested.
- [ ] Scaling demo: commands, screenshots and logs for scale-up and scale-down are in the evidence folder.
- [ ] Outcome retraining workflow: numerical/uncertainty thresholds documented; one promoted and one rejected predictor on record; extraction config changes validate and version data, not train weights; no held-out access.
- [ ] Final report with every number used in the video and the blog; the null results (if any) are stated.
- [ ] Video: MP4, at least 720p, 6 minutes at most (checked with `ffprobe`); blog: 600-800 words, published, general audience, visuals; self and peer review forms done.
- [ ] Showcase: public URL on GCP answers from a phone on mobile data; QR code scanned on two phones; fallbacks tested; two rehearsals done.
- [ ] Release gate A-D recorded; anything not run is marked "not released"; `docs/STATUS.md` final; cloud teardown plan with owners.
- [ ] M5-09 (stretch): its state is written (decisions D20-D22, what ran, what did not, what continues after the course); nothing is presented as investment advice (D20 (a), ADR-0037).

## Audit status

| Item | State |
|---|---|
| All nine plans | `proposed`, not yet audited (M5-09 added 2026-10-15) |
| Decisions needed early | D11 for MS5 by 11-17 (MS3 part decided, ADR-0024); D10 GKE rule decided 2026-11-12 (ADR-0039; the cap is set when M5-01 needs the cluster); D14 decided 2026-10-25 (ADR-0018); D13 decided 2026-11-12 (ADR-0036); D20 decided 2026-11-12 (ADR-0037); D21 approved for 22-indicator acquisition; D22 decided 2026-11-12 (ADR-0040); D23 decided 2026-11-12 (ADR-0038) |

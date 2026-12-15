# Milestone 5 — deployment and final delivery (showcase Mon 2026-12-14; due Tue 2026-12-15, 10:00 PM ET)

Index of the MS5 plans. Roadmap: [`../README.md`](../README.md). Course page: https://harvard-iacs.github.io/2026-AC215/milestone5/ (fetched 2026-12-06).
**Sync rule:** a change here and a change in the roadmap or in a plan file go in the same PR (AGENTS.md section 9).

Course goal: production-ready deployment on Kubernetes and public communication of results through a live showcase. Late submissions are not accepted. Submit through the course portal: the GitHub repository link (`main`), the video file, the blog post link and the self / peer review forms.
Project goal for MS5 (team proposal): final evaluation adding Q3-2026 claims that resolved during the semester; GKE with CI/CD that deploys on merge (>= 70% coverage); scheduled retraining that ships a new model only if it beats the current one; video, blog, showcase. Explanations of served probabilities (the standard goal, M4-10) are regenerated for rescored claims and shown in the demo.
Ultimate goal (stretch, added 2026-10-15, [ADR-0008](../../decisions/ADR-0008-explanation-and-recommendation-goals.md) accepted 2026-11-12): M5-09 is an LLM fine-tuned to turn the predicted probability, the company's stock data up to `t0` and macro data published by `t0` into an investment recommendation, with labels from returns after the target period. It is not required by 2026-12-15, is not staffed in the split of 2026-12-06, and may continue after the course. D20 is decided (a), ADR-0037: it is a research statistic, never shown as advice (AGENTS.md section 5). D23 is decided (ADR-0038); there is no fine-tuning for now (D22, ADR-0040). Raw macro acquisition has separate D21 approval.

Macro acquisition follows the owner-selected 22-indicator original-provider table ([ADR-0009](../../decisions/ADR-0009-first-tier-macro-acquisition.md), D21; M5-09.2 has completion links). Other 5 first-tier indicators deferred. Revised-value features: D23 decided (ADR-0038): the latest vintage available at t0, from the Philadelphia Fed real-time data set (an approved source); the 22 indicators' historical vintages are incomplete. M5-09 has no fine-tuning for now (D22, ADR-0040). Publication dates govern alignment, including revisions and daily series.

M5-01/02 deploy and test numerical outcome serving with versioned claims and cached LLM inference; M5-03 alone retrains the outcome model. M5-06 demonstrates a forecast against a separate later XBRL actual and uses frozen caches/artifacts for the offline fallback (ADR-0005).

## Grading weights (course page, fetched 2026-12-06)

| Component | Points | Where the plans put the effort |
|---|---|---|
| Video presentation | 12 (50%): clarity, technical depth, demo quality, communication of challenges and solutions | M5-07 (video lead paranxia919); demo footage from M5-01 and M5-06; numbers from M5-05 |
| Blog post | 7.2 (30%): writing quality, accessibility for a general audience, visuals, effectiveness in communicating the project's value | M5-07 (blog lead ewu18); numbers and figures from M5-05 |
| GitHub repository | 2.4 (10%): technical depth, final code quality, at least 70% test coverage, ML workflow validation, coding style, repository structure | M5-01, M5-02, M5-03, M5-08 (+ M5-04, M5-05 for depth) |
| Group flair | 1.2 (5%): creativity, originality, distinctive presentation of the project | M5-06.13 |
| Peer evaluation | 1.2 (5%): individual contributions, collaboration, feedback from teammates | M5-07.7 |

24 points. The showcase carries no points of its own; the Best of Show award is judged there (innovation and impact, technical complexity and robustness, clarity of presentation). The video and the blog are 80% of the grade: from the code freeze (12-10) they are every member's first priority.

## Course requirements and where each is covered

| Id | Course requirement (page text, shortened) | Covered by | Evidence at submission |
|---|---|---|---|
| C5.1 | Deploy to a Kubernetes cluster; demonstrate scaling by manually increasing and decreasing load or replica counts; document commands with screenshots or logs | M5-01 | `docs/deployment.md`, `docs/evidence/ms5/scaling/` |
| C5.2 | GitHub Actions: unit tests across every container; integration tests against the exposed API on every pull request; deploy to the cluster when changes merge to `main`; at least 70% line coverage for API and backend code; document which functions and modules lack tests | M5-02 | workflow runs, `docs/testing-gaps.md` |
| C5.3 | ML workflow: preprocessing, training and evaluation in the pipeline; automated retraining and deployment from new data or code updates; models validated against performance thresholds so only qualifying models deploy; thresholds defined and documented with values | M5-03 (+ M5-04 for new data) | pipeline runs showing one promotion and one rejection, ADR with thresholds |
| C5.4 | Repository: well-structured, modular; README with prerequisites and setup, deployment instructions, usage with examples, known issues and limitations; submit `main` | M5-08 | root `README.md`, tag `v1.0-final` |
| C5.5 | 6-minute video: problem and solution, technical architecture and key components, live demo, challenges and solutions; MP4, at least 720p | M5-07 | the MP4 |
| C5.6 | Blog post of 600-800 words for a general audience: problem, solution, technical approach, impact; visuals or diagrams; published on the course site through one pull request to Harvard-IACS/AC215-Projects (Ed post #178) | M5-07 | the course pull request and its page |
| C5.7 | Self and peer review forms (peer evaluation is 5% of the grade) | M5-07 | submitted forms |
| C5.8 | Showcase Mon 2026-12-14: 1-hour booth slot; fully functional app hosted on GCP or AWS with a public URL; QR code; teams bring any equipment beyond the monitor | M5-06 | URL, QR, booth kit checklist |
| C5.9 | Group flair: creativity, originality and a distinctive presentation of the project | M5-06 (M5-06.13) | the logo and palette in the app, booth, video and blog |

## Plans

| Plan | File | Stage | Owner | Internal due | Depends on | Status |
|---|---|---|---|---|---|---|
| M5-01 Deploy the application on GKE, document the commands, and demonstrate manual scaling | [`01-gke-deployment-and-scaling.md`](01-gke-deployment-and-scaling.md) | mlops | juyuanjuyuan | 2026-12-09 | M4-07, M4-09 | in-progress |
| M5-02 CI/CD - tests on every container and PR, 70% coverage, deploy to GKE on merge to main | [`02-cicd-and-coverage.md`](02-cicd-and-coverage.md) | mlops | ewu18 | 2026-12-09 | M4-07, M5-01 | done |
| M5-03 ML workflow - automated retraining and a promotion gate so only qualifying models deploy | [`03-ml-workflow-retrain-and-gates.md`](03-ml-workflow-retrain-and-gates.md) | mlops | longtimenos | 2026-12-09 | M3-03, M5-02, M5-04 | done |
| M5-04 Incremental ingest of new filings, a new processed run, extraction of new filings only, resolution and rescoring | [`04-incremental-ingest-and-rescoring.md`](04-incremental-ingest-and-rescoring.md) | ingest/process | longtimenos | 2026-12-08 | M3-01, M3-02, M3-03 | done |
| M5-05 Final evaluation on the prospective set, and the final report that every other deliverable quotes | [`05-final-evaluation-and-report.md`](05-final-evaluation-and-report.md) | eval | longtimenos | 2026-12-09 | M4-02, M4-03, M5-04 | in-progress |
| M5-06 Showcase booth - public URL, QR code, demo script, fallbacks and rehearsals | [`06-showcase.md`](06-showcase.md) | web/mlops | emilyyyliuu | 2026-12-13 | M5-01, M5-05 | in-progress |
| M5-07 Six-minute video, 600-800 word blog post, self and peer review forms, and the submission package | [`07-video-blog-peer-review.md`](07-video-blog-peer-review.md) | docs | paranxia919 (video), ewu18 (blog) | 2026-12-13 | M5-05, M5-06 | in-progress |
| M5-08 Release gate, final README, repository hygiene and teardown plan | [`08-release-gate-and-final-repo.md`](08-release-gate-and-final-repo.md) | docs | longtimenos | 2026-12-12 | M5-01, M5-02, M5-03, M5-04, M5-05, M5-06, M5-07 | in-progress |
| M5-09 Ultimate goal (stretch) - an LLM fine-tuned to turn the predicted probability, point-in-time stock data and macro data into an investment recommendation | [`09-investment-recommendation-llm-stretch.md`](09-investment-recommendation-llm-stretch.md) | predict | TBD | 2026-12-13 | M3-04, M4-02 | proposed |

## Who does what (assigned 2026-12-06)

| Member | Plans | Hands over | Key dates |
|---|---|---|---|
| juyuanjuyuan | M5-01 in full: domain and HTTPS, cluster, manifests, scaling demonstration, `docs/deployment.md`, the explanation bundle (M5-01.8); scaling up before and down after the showcase | to ewu18: the cluster and the deploy identity; to paranxia919 and emilyyyliuu: the stable public URL; to longtimenos: `docs/deployment.md` (all by 12-08) | URL 12-08; scaling 12-09 |
| ewu18 | M5-02 (CI/CD, 70% gate, `docs/testing-gaps.md`, deploy on merge); blog lead (M5-07.4-.6) | the deploy run link for the README and the video | CI/CD 12-09; blog draft 12-10; course-site pull request open by 12-15 08:00 ET, merged by 22:00 ET |
| longtimenos | M5-03 and M5-04 to the end (promoted pointer in the API, prospective set); M5-05 final evaluation, `numbers.md`, figures; M5-08 README assembly and release gate | to everyone: `numbers.md` and the figures (the only source of numbers for the video, the blog and the booth); to juyuanjuyuan: the cut-off label run | cut-off 12-07; numbers 12-09; README 12-12 |
| emilyyyliuu | M4-06 leftovers first; M5-06 showcase (mobile layout, QR code, demo path, booth kit, fallbacks, rehearsals); group flair (M5-06.13) | to paranxia919: the demo path that the video records | demo path 12-10; booth 12-13 |
| paranxia919 | video lead (M5-07.1-.3: script, storyboard, recording plan, editing, `ffprobe`); M5-05.9 (explanation layer) | to ewu18: the shared story outline | outline 12-08; recording 12-11; final 12-13 |
| everyone | presents their own part in the video; booth rotation; their own self and peer review forms; reviews | | recording 12-11 |

## Schedule (from 2026-12-06)

| Date | What must be true |
|---|---|
| Sun 12-06 | Owners assigned. D10: the GKE cap and the teardown date agreed before the cluster is created (M5-01.1). Ask the TF: public read-only URL on GKE (D11 for MS5) and the showcase slot (M5-06.1). |
| Mon 12-07 | **Data cut-off**: the label run of the weekly refresh (M5-04.9; if it fails, the last published label run). Cluster and manifests (M5-01.1-.2); hostname chosen (M5-01.4). Gate 50 -> 70 and `docs/testing-gaps.md` (M5-02.2-.3). |
| Tue 12-08 | Public HTTPS URL on GKE serving the bundle built on the cut-off run, with explanations (M5-01.3, .4, .8); deploy identity handed to M5-02. Prospective set frozen (M5-04.7). One story outline shared by the video and the blog. |
| Wed 12-09 | Deploy on merge proven by a merge (M5-02.6). Scaling evidence (M5-01.5). The promoted pointer reaches the API (M5-03.6). Final evaluation, `numbers.md` and figures frozen (M5-05). |
| **Thu 12-10** | **Code freeze** (fixes only, M5-08.8). Video script final; blog draft complete; demo path frozen (M5-06.6); the visual identity agreed (M5-06.13). |
| Fri 12-11 | Video recorded, every member presenting their part. Blog read by two people outside the team (M5-07.5). Release gate run on a clean checkout (M5-08.3). |
| Sat 12-12 | Video cut 1 reviewed by the team. Blog and README final. Booth rehearsal 1; QR code scanned on two phones. |
| Sun 12-13 | Video final (`ffprobe`: MP4, at least 1280x720, at most 360 s). Blog published after every member agrees. Booth rehearsal 2; upload test of the submission files; scale up. |
| **Mon 12-14** | **Showcase** (1-hour slot; confirm the time). Scale down after. |
| Tue 12-15 | Tag `v1.0-final`; submit by 12:00 ET (deadline 10:00 PM ET, no late submissions); forms done. |

## Scope tiers (cut from the bottom)

| Tier | Tasks |
|---|---|
| Course minimum (never cut) | M5-01.1-.5, .8; M5-02.1, .2, .3, .4, .6; M5-03.1-.4, .6, .7 (thresholds documented; a promotion and a rejection demonstrated; a promoted model reaches the API; the code-change trigger .3 is the course's "code updates"); M5-06 (public URL, QR code, booth kit, fallbacks, group flair .13); M5-07; M5-08 |
| Team extension (the team's own proposal; the course page does not ask) | M5-04 (incremental ingest, rescoring, prospective set); M5-05 (final evaluation, report); M5-03 new-data trigger (.5) |
| Stretch | M5-09 ultimate goal (recommendation LLM; may continue after the course); HPA autoscaling demonstration (M5-01.7, cut 2026-12-11); canary rollout; a daily scheduler in production; other extension goals of the team proposal (not planned) |

Cut order: stretch (M5-09 first; not staffed on 2026-12-06), then the scheduled trigger (manual `workflow_dispatch` is enough for the course), then the prospective-set evaluation (report the held-out result of M4-02 and explain), then the final-report polish; never the release gate, the video, the blog or the booth.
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
- [ ] Group flair: the logo and palette appear in the app, on the booth card, in the video's title and end cards and in the blog.
- [ ] Release gate A-D recorded; anything not run is marked "not released"; `docs/STATUS.md` final; cloud teardown plan with owners.
- [ ] M5-09 (stretch): its state is written (decisions D20-D22, what ran, what did not, what continues after the course); nothing is presented as investment advice (D20 (a), ADR-0037).

## Audit status

| Item | State |
|---|---|
| All nine plans | Owners assigned 2026-12-06 (teammates confirm in the PR review); M5-01 (2026-12-08, PR #279), M5-02 (2026-12-06, PR #276), M5-03, M5-04 and M5-05 (2026-12-09), M5-07 (2026-12-11, PR #312) `in-progress`, the others `proposed`; M5-09 not staffed |
| Decisions needed now | D11 for MS5: public read-only on GKE, re-confirmed with the TF; the blog byline (M5-07.6; the platform is the course site, Ed post #178). Decided 2026-12-08 (M5-01): D10's GKE line item (USD 50, owner juyuanjuyuan; teardown after the course grades are final, set 2026-12-14) and the hostname (`8-233-109-244.sslip.io`). Decided earlier: D13 (ADR-0036), D14 (ADR-0018), D20 (ADR-0037), D21 (22 indicators), D22 (ADR-0040), D23 (ADR-0038) |

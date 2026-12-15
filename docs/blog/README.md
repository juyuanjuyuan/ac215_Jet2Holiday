# Blog post (M5-07.4 to M5-07.6)

The post is published as a page of the course site, [AC215 Student Projects](https://harvard-iacs.github.io/AC215-Projects/), through a
pull request to [Harvard-IACS/AC215-Projects](https://github.com/Harvard-IACS/AC215-Projects) (Ed post #178; instructions:
https://harvard-iacs.github.io/AC215-Projects/submit.html). The pull request must be open by 2026-12-15 08:00 ET and merged by
22:00 ET.

`claim-ledger/` is that page, ready to copy to `projects/ac215-fall-2026/claim-ledger/` in a fork of the course repository: `index.qmd`
(Quarto; front matter from the course template), `cover.jpg` (1200 x 675, under 1 MB) and the five figures it shows (four from the
app, one architecture overview; the full diagram is linked) (each under 1 MB,
each with `fig-alt`). It replaces `docs/blog/draft.md`, which since 2026-12-15 only points here (kept because earlier work log entries cite it).

## Checks
- `python3 scripts/count_words.py docs/blog/claim-ledger/index.qmd --min 600 --max 800`: 742 words on 2026-12-15. It leaves out the
  front matter, the image captions and `fig-alt`. The captions are shown on the page: with them the page has 796 words.
- `python3 scripts/check_numbers.py docs/blog/claim-ledger/index.qmd`: every digit in `docs/report/numbers.md`, alt text included.
- The course's own check: copy the folder into a clone of the course repository and run `python3 scripts/check_projects.py` there
  (needs PyYAML). 2026-12-15 02:20 ET: "Checked 20 projects in 1 term folders: no problems found." 
- Optional preview: `quarto render projects/ac215-fall-2026/claim-ledger/index.qmd` in that clone (Quarto 1.11.9, the course's version).

## Still open before the pull request is merged
- **Authors:** filled 2026-12-15 by ewu18 (Brian Fan `longtimenos`, Emily Liu `emilyyyliuu`, Juyuan Huang `juyuanjuyuan`, Mingjun
  Wu `ewu18`, Sylvia Xing `paranxia919`). The course checklist asks that every member agreed to publish the page; confirm before
  ticking it.
- **Demo video:** the team's 6-minute video on Google Drive (`Claim Ledger Team Demo Video Presentation.MOV`), filled 2026-12-15.
  Open it in a private window before submitting: the course requires it to play without signing in.
- **The pull request:** https://github.com/Harvard-IACS/AC215-Projects/pull/47, opened by ewu18 on 2026-12-15 03:41 ET from
  `ewu18/AC215-Projects` branch `add-claim-ledger` (commit `15f56de`, the folder as of this branch's `c079e47`; then `81e24ff` at 04:15 ET, the folder as of `2e0f4c4`: the logo
  cover and the home-page screenshot in the body). Its *Check pull
  request* workflow passed. Staff must merge it by 22:00 ET. To change the page: edit here, copy the folder to the fork's
  `projects/ac215-fall-2026/claim-ledger/`, commit and push to the same branch (never a second pull request).
- M5-07.5: the factual check by a team member and two outside readers.

## Review notes (not published)
- Every number is in `docs/report/numbers.md`: 350 `[D1]`; 88% of 561 `[H2]` `[H1]`; 89% `[S8]`; 78% `[H5]`; 91% and
  44 `[P5]` `[P2]`. Claims without a number: the estimate is closer than the guidance midpoint `[H3]`;
  the early (t0) probability is not better than the historical rate `[H8]`; the weekly model (B2p) is better nearer the release
  `[H12]`-`[H14]` but not better than the analysts' consensus `[H15]`; trading `[T1]` `[T3]` `[T11]`. "Four in five" is the
  interval's target coverage `[H5]`, written in words. "Claims from before 2025" are development claims. The text quotes only tier 3 (89%, `[S8]`): the app's Ladder page (shown) gives
  tier 1 72% and tier 2 73% (`/v1/ladder`, M4-05 `direction_v1`, 194 and 642 scored claims), while `[S6]` `[S7]` (M4-03, 186 and 578)
  give 73% and 75%; so the text says "well above the vaguer kinds" and quotes neither (ewu18, 2026-12-15; the numbers-table rule of
  M5-05.7).
- The opening and the dynamic example: 13% to 17% `[X1]` `[X2]` (McCormick's FY2026 guidance, 8-K of 2026-01-22), 28% `[X4]`, 79%
  `[X5]`, 97% `[X7]`, $2.0 billion `[X8]`, 35% `[X10]`, 9% `[X11]`: two live claims replayed by the served B2p (`dynamic.history`;
  `docs/evidence/ms5/blog_dynamic/README.md`). It is a replay, not what the app showed at the time; the caption says so. The figure
  is the app's own claim-page chart for both claims (PR #327, live since 2026-12-15), labelled at the reports
  (`docs/evidence/ms5/blog_screenshots/README.md`, "The replay figure").
- Screenshots: McCormick's ledger and its FY2022 revenue claim (a development claim, not held out), from the live API's answers of
  2026-12-15 rendered by the deployed frontend code (`docs/evidence/ms5/blog_screenshots/README.md`). Numbers visible only in a
  screenshot are not quoted in the text. The cover is juyuanjuyuan's logo cover (PR #330, `docs/blog/cover.jpg`, MD5 `e414b7a1...`, his suggested `image-alt`); the home
  page's screenshot is in the body under "What we built".
- The live app link (https://8-233-109-244.sslip.io) works until the GKE teardown after grades (D10 change of 2026-12-14,
  `docs/deployment.md`); the course page stays up after that, so the link will then break. The repository link stays.
- The architecture figure (`docs/design/architecture.png`) still shows M5-09's "investment-recommendation LLM" box, labelled future
  work and research only. The page says "not investment advice"; whether to keep that box in a public figure is the team's call.
- Technical terms in "How it works", checked against the repository on 2026-12-15: extraction with Claude Sonnet on the 8-K release
  and the 10-K/10-Q MD&A, reviewed few-shot examples, a verifier call (keep / fix / drop) (`src/extract/`, STATUS); verdicts from
  first-reported XBRL, then the company's release or later filings (ADR-0032); LightGBM quantile regressors with split-conformal
  calibration (`src/predict/README.md`, ADR-0028); TabPFN for the weekly model (`src/explain/README.md`, the app footer); LLM + BM25
  retrieval explanations (`src/explain/`); FastAPI, React (`src/api`, `src/frontend`); GKE Autopilot (`docs/deployment.md`);
  `deploy.yml` with smoke test and rollback; the Monday Scheduler run with its release gate (`docs/runbooks/incremental-update.md`);
  the Vertex AI pipeline train -> evaluate -> gate -> promote (`ml-workflow.yml`, M5-03); W&B (ADR-0026).
- "The honest part" was folded into one paragraph at the end of "Results", then cut to the disclaimer alone (ewu18, 2026-12-15 02:26;
  the early-probability and trading results stay in the final report; the disclaimer stays because AGENTS.md section 5 requires it
  wherever results are shown). Before that it was folded (ewu18, 2026-12-15: the course asks for problem, solution,
  technical approach and impact); the selection-bias numbers (46%, 48% to 94%) are no longer quoted. "What we learned" made way for
  "Why it matters" (impact).
- The reproducibility sentence ("Every run is written create-only under a new run id with its data version and code commit") follows
  AGENTS.md section 5 (create-only layers, new run ids) and the run records (config, data version, code commit). Costs (C20, C21) and the
  GKE scaling test are left out (ewu18, 2026-12-15; the scaling figures are not in the numbers table).

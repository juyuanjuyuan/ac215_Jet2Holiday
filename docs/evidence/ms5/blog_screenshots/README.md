# Blog screenshots of the app (M5-07.4), 2026-12-15

Two screenshots in the blog page (`docs/blog/claim-ledger/index.qmd`; first in `docs/blog/draft.md`, since removed), taken by ewu18's agent session (`docs/worklog/ewu18/1215.md`, branch
`ewu18/docs-blog-app-screenshots`). Nothing was deployed or written to the bucket.

| File | Page | Why this page |
|---|---|---|
| `docs/blog/claim-ledger/app_ledger_mkc.png` | `/companies/0000063754` (McCormick's ledger), top of the page | The post's "solution" paragraph: a track record per metric family and horizon next to the peer base rate, with n and an interval. McCormick is the company of the post's dynamic example. |
| `docs/blog/claim-ledger/app_claim_mkc_fy2022.png` | `/claims/2d1e043708d923028961%231` (McCormick, FY2022 revenue, 8-K of 2022-10-06; development set), top of the page | The post's "click any verdict to read the sentence it came from": the verdict (fulfilled), the guided range, the reported value and the model's range, the source sentence ("from comparable to 2021 to an increase of 2%", read as 0% to 2%), the link to the filing and how the verdict was checked. |

## How they were taken
1. The live app (https://8-233-109-244.sslip.io, `/v1/version` `code_commit` `09a47a45`, label run `labels_20261209_r1`) was opened in
   the Claude desktop app's built-in browser. Each page's API calls were read from the browser's resource timing, and the same GET
   requests were saved as returned: `api_capture.json.gz` (a JSON object, request path -> response body; 10 responses, the last two
   added in a second capture at 2026-12-15 06:05 UTC that returned the first eight unchanged; the claim list
   of the ledger page is 637,533 bytes uncompressed). The workspace shell cannot reach sslip.io (proxy 403), and the built-in
   browser's own screenshots are at most 800 px wide, too small for the post.
2. The pages were rendered from the deployed frontend code against those responses: `mock.py` serves them on :9077, and
   `API_UPSTREAM=http://127.0.0.1:9077 npx vite --port 3077` runs the frontend of PR #327's head `14bb975f`, which is `main` `09a47a45`
   plus the claim page's replay chart only (no change to the two pages above). Fonts are bundled (`@fontsource/inter`), so no font
   is substituted.
3. `shoot.py <out_dir>` screenshots them in headless Chrome (`/usr/bin/google-chrome`, playwright 1.65.2), 1280 px wide, device scale
   factor 2, dark colour scheme. The post uses the top 1,400 px (ledger) and 1,705 px (claim page) of the full-page images, at 2x.
4. Rerun from the committed `mock.py`, `shoot.py` and `api_capture.json.gz`: the two crops are pixel-identical to the committed PNGs
   (PIL `ImageChops.difference(...).getbbox()` is `None` for both).

## Checked against the live app
The same two pages in the built-in browser (live, 2026-12-15 about 01:00 ET) show the same content: McCormick's ledger with revenue
57% (n = 124) against a peer base rate of 73% (n = 5608), capex 38% (n = 42) against 30%, gross margin 48% (n = 25) against 63%, 2308
claims, 191 scored; the claim page with "fulfilled", "reported 0.5%", the guided 0.0% to 2.0%, the model's 80% interval and the sentence
"McCormick expects 2022 sales to range from comparable to 2021 to an increase of 2%". On both, the live page and the render have the
same layout (the "guidance" label touches the dotted line of the reported value in both). These values are visible only in the screenshots; the post's text does not
quote them (they are not in `docs/report/numbers.md`).

## Notes
- The claim shown was issued in 2022, a development claim. A 2025 McCormick claim (`610cdb2704cbdfa850f0#1`) was tried first and
  dropped because it is held out; its responses stay in the capture (`shoot.py` still renders it) but no image of it is in the post.
- Both pages carry the API's notice in their footer (not investment advice; a miss is not an accusation of bad faith), below the crops;
  the post says it in its own text.
- Also rejected: the home page (it says little the text does not), and McCormick's FY2026 claim page with the replay chart (PR #327; it
  repeats the post's dynamic-example figure and is not live until #327 is merged and deployed).

## The replay figure: `docs/blog/claim-ledger/app_probability_replay.png` (2026-12-15, after PR #327 was deployed)
The claim page's "Probability over time" chart (ADR-0051 amendment, PR #327; live since `671fc324`) for McCormick
`8d3c1b4fe24794c65672#1` and Pegasystems `7192f645d3fc12a5df88#1`, stacked into one figure in the app's own style. It replaces the
matplotlib figure `docs/report/figures/dynamic_examples.png` on the blog page (that figure is unchanged for the report).
1. The live API's answers were saved from the built-in browser at 2026-12-15 06:58 UTC (`/v1/version` `671fc324`):
   `api_capture_replay.json.gz`. Both claims' replayed weekly probabilities (`dynamic.history`, 47 and 45 points) are identical to
   the capture behind the post's numbers X1-X13 (`docs/evidence/ms5/blog_dynamic/api_capture.json`, 04:48 UTC): same dates, no value
   differs by more than 0.00006.
2. `annotate_replay.py <out_dir>` renders both claim pages with the deployed frontend code (`main` `796f499`, whose `src/frontend` is
   identical to the render's `14bb975`) against `mock.py api_capture_replay.json.gz`, 1100 px wide at 2x. In the page it: matches the
   replay line's points to the history dates (the check fails if the counts differ), adds a white dot and a label at the weeks of the
   quarterly reports (MKC 28% -> 79%, 84%, 97%; PEGA 35% -> 9%, 13%, 3%: numbers X4-X7, X10-X13), puts the company and its guidance in
   the section heading, hides the caption, the value tables and the second legend below or beside the chart, and crops the section.
   The chart itself (line, gold published points, end label, axes) is the app's, unchanged.
3. The end labels (98% and 2%) are the app's current published values (2026-12-09); the post's text quotes the replayed values at the
   reports, which the labels show.

## The ladder: `docs/blog/claim-ledger/app_ladder_revenue.png` (2026-12-15)
The Ladder page (`/ladder`, revenue) from the nav bar down to the three tier cards, in place of the matplotlib figure
`docs/report/figures/ladder.png` on the blog page (unchanged for the report). `ladder.py <out_dir>` renders it with the deployed
frontend against `mock.py api_capture_ladder.json.gz` (the live API's answers of 2026-12-15 07:06 UTC, `/v1/version` `671fc324`),
1100 px wide at 2x, and stops 20 px under the tier cards (the tier-0 callout and the selection table stay off the crop).
- The page's tiers (M4-05 `direction_v1` on development rows): tier 3 5734 of 6458 (89%), tier 2 471 of 642 (73%), tier 1 140 of 194
  (72%). The numbers table's S6-S8 (M4-03, `docs/evidence/ms4/m4-03_selection/ladder.csv`) give tier 3 the same 6458 claims and
  89%, but tier 2 75% of 578 and tier 1 73% of 186. The post's text therefore quotes only tier 3's 89%.
- Checked against the live page in the built-in browser: same values and layout.

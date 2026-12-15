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

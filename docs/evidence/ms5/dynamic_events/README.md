# Claim page: report and guidance markers on the probability chart (contract 1.6.0, ADR-0052), 2026-12-15

Local run by ewu18's agent session (`docs/worklog/ewu18/1215.md`, branch `ewu18/api-dynamic-events`). Not the deployed page:
deploy on merge ships it.

## How it was run

- **Inputs from the deployed API** (https://8-233-109-244.sslip.io, code `671fc324`, label run `labels_20261209_r1`, read in the
  built-in browser on 2026-12-15 about 03:40 ET): every claim of McCormick (cik 63754, fiscal year end November) and Pegasystems
  (cik 1013857, December) from `GET /api/v1/companies/{cik}/claims`, kept as `live_rows.json`: the scorable claims issued in 2026
  (the fields `_events` compares) and every filing of 2026 that the bundle serves (accession, form, date).
- **Mock API** `mock_api.py` (run with `uv run --project src/api python docs/evidence/ms5/dynamic_events/mock_api.py <repo>
  docs/evidence/ms5/dynamic_events/live_rows.json 9061`): the two claim items in the API's real shape (the synthetic test bundle's
  open claim, overwritten with the captured fields of `docs/evidence/ms5/blog_dynamic/api_capture.json`: guidance, source, the 47 and
  45 replayed points and the published points), and `dynamic.events` computed by `src/api/main.py` `_events` on `live_rows.json`.
  The analyst, combined and family blocks and the explanation are blanked.
- **Frontend:** `API_UPSTREAM=http://127.0.0.1:9061 npx vite --port 3061`, headless Chrome (`/usr/bin/google-chrome`) through
  `uv run --no-project --with playwright==1.65.2`, 1200 px and 390 px wide.

## What `_events` returns, against the report dates of the blog evidence

| Claim | Events (date, kind, form, fiscal period) | Blog evidence (`../blog_dynamic/README.md`) |
|---|---|---|
| McCormick `8d3c1b4fe24794c65672#1` (t0 2026-01-22, as_of 2026-12-09) | 2026-03-31: Q1 report (10-Q `0000063754-26-000192`), guidance reaffirmed (8-K `-000189`, 10-Q `-000192`); 2026-06-25: Q2 report (10-Q `-000274`), reaffirmed (8-K `-000270`, 10-Q `-000274`); 2026-10-01: Q3 report (10-Q `-000329`), reaffirmed (8-K `-000326`, 10-Q `-000329`). 9 events, 3 days | Q1 2026-03-31, Q2 2026-06-25, Q3 2026-10-01, outlook reaffirmed each time: same dates |
| Pegasystems `7192f645d3fc12a5df88#1` (t0 2026-02-10, as_of 2026-12-09) | 2026-04-21 Q1 report (10-Q `0001013857-26-000026`), 2026-07-21 Q2 (`-000050`), 2026-10-20 Q3 (`-000058`). No later revenue guidance. The 10-K of 2026-02-10 is the claim's own day and is not counted (after t0 only) | Q1 2026-04-21, Q2 2026-07-21, Q3 2026-10-20, no revenue outlook given: same dates |

Pegasystems' 10-Qs are in the bundle because each carries other extracted claims (not its revenue guidance). A 10-Q with no extracted
claim at all would not be (ADR-0052, Consequences).

## Coverage across the live claims (an estimate)

In the same browser session, every claim issued from 2025-06-01 (`GET /api/v1/claims?issued_from=2025-06-01`, 24,297 claims) and
every open claim (`?state=open`, 1,361) were read, and the report events of each live claim with an available dynamic probability
were counted the way `_events` counts them (10-Q / 10-K filings carrying a claim, and XBRL facts of resolved claims). Reports that were
due: a fiscal quarter end (from `fye_month`) plus 45 days inside (t0, as_of]. Result: 603 live claims with a probability, 562 with at
least one report due; none found for 148 (26%), all found for 239 (43%); 845 of 1,280 due reports found (66%). The 45-day rule is a
stand-in for the true filing dates, and facts of claims issued before 2025-06-01 were not read, so the share found is approximate.

## Screenshots (checked by eye)

| File | What it shows |
|---|---|
| `mkc_claim.jpg` | McCormick: dashed lines on 2026-03-31, 06-25 and 10-01, each labelled "Qn report" and "guidance reaffirmed"; the replay's jumps (0.28 to 0.79 in the week of 2026-04-02, 0.72 to 0.84 on 06-25, 0.75 to 0.97 on 10-01) sit at the lines; the legend and caption say the lines mark filings, not causes |
| `mkc_claim_hover.jpg` | Hover on the week of 2026-04-02: "Filed since the previous point: Q1 report (10-Q), guidance reaffirmed (8-K), guidance reaffirmed (10-Q)" |
| `pega_claim.jpg` | Pegasystems: "Q1 report" 2026-04-21, "Q2 report" 2026-07-21, "Q3 report" 2026-10-20; the drop after Q1 and Q3 and the rise after Q2 sit at the lines |
| `mkc_claim_390px.jpg` | 390 px: the Q2 report label would overlap the Q1 label and is left out (its line, the hover readout and the table keep it) |

Not investment advice. A miss is not an accusation of bad faith.

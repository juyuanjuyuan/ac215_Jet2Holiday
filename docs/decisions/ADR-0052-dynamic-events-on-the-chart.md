# ADR-0052: Contract 1.6.0 marks reports and later guidance on the probability chart (`dynamic.events`)

- Status: accepted 2026-12-15
- Date: 2026-12-15
- Raised by: ewu18, in `docs/worklog/ewu18/1215.md` (entry "Claim page: report and guidance markers on the probability chart")
- Decided by: team decision relayed by ewu18 on 2026-12-15 02:35 ET: longtimenos (predict, M4-11, the producer of the dynamic
  probability) and juyuanjuyuan (api, M3-05; GKE, M5-01) approve. The change is additive. emilyyyliuu (frontend owner, M4-06, the
  consumer) is tagged in the PR. The design (option 2) was chosen by ewu18's agent session after reading the code, for the reasons below.

## Context

- Since the ADR-0051 amendment (PR #327) the claim page's "Probability over time" charts `dynamic.history`, the weekly probability the
  frozen B2p replays from the filings public at each date. The line jumps after the company reports a quarter or repeats or changes
  its guidance, but the chart does not say when those happened. The blog figure `docs/report/figures/dynamic_examples.png` (PR #326)
  marks them, with dates curated by hand for two claims (`docs/evidence/ms5/blog_dynamic/README.md`). The app needs them for every
  live claim, from data.
- What the model reads is `src/predict/dynamic.py` `events(X, M, Q, i, start, end)`: later mentions of the same guidance (same cik,
  target label and quantity; `guidance_reaffirmed` if op and both bounds are equal, else `guidance_updated`, dated by acceptance) and
  the company's reported quarters (`quarter_reported`, from the processed XBRL quarters, dated by the facts' known date).
- The serving table keeps these only between the last two snapshots (`dynamic.changes`). There is no per-claim list over the whole
  history in the bundle.
- What the bundle does hold: every served claim of the company (`claims.parquet`: t0, accession, metric family, target period,
  comparison, guidance, the first-reported fact's accession and filed date of resolved claims), the filings that carry a claim
  (`filings.parquet`: form, filing date; not every 10-Q), and the company's fiscal year end (`companies.parquet` `fye_month`).
- Priority on 2026-12-15: the course submission is due 22:00 ET; nothing may put the live app at risk.

## Options

1. **Producer side (A).** `serve.py dynamic` writes `events()` for (t0, as_of] as a new column; `bundle.py` passes it through; the API
   serves it. Faithful: the same dates and filings the model read. Costs: predict, api and frontend change; it needs a new serving run
   (a create-only `models/serving_*` write) and a data redeploy of the bundle (`docs/deployment.md` section 6), which need bucket
   credentials and Docker on a teammate's machine (AGENTS.md section 3). The cloud session that built this has neither, and the
   weekly refresh would not run before the deadline.
2. **API side (B).** The API derives the events at request time from the bundle's served claims, filings and companies. Code only
   (api, frontend), shipped by deploy on merge; no serving run, no bundle rebuild. Limits below.
3. Do nothing: the chart stays unexplained.

## Decision

Option 2, contract **1.6.0** (additive): the `dynamic` block of a live claim with an available probability has `events`, oldest first,
each `{date, kind, source_id, filing_url, form, fiscal_period}`; empty otherwise (held-out, development, purged, not available).

1. **Window** (t0, `dynamic.as_of`]: after the claim's issue day, up to the current snapshot, as `events()` counts them.
2. **Later guidance** (`guidance_reaffirmed`, `guidance_updated`): a scorable served claim of the same cik, metric family, target
   period, comparison, base period and unit, issued (t0) in the window. Reaffirmed when op, value, low and high are equal (as
   `_same()` compares op and both bounds), else updated. One event per filing and kind (a filing that repeats the guidance in two
   sentences is one event); `source_id` is the first such claim's id, `form` the filing's form.
3. **Reports** (`quarter_reported`): a 10-Q or 10-K of the company dated in the window, from two sources in the bundle: the
   first-reported XBRL fact of any resolved claim of the company (`fact_accession`, dated by `fact_filed_date`; XBRL verdicts only),
   and the company's 10-Q / 10-K filings in `filings.parquet` (dated by `filing_date`). One event per accession, the fact's date
   first. `source_id` is the accession. `fiscal_period` is `Q1`, `Q2`, `Q3` or `FY`: `FY` for a 10-K; for a 10-Q the last fiscal quarter
   that ended before the filing date, counted from the company's `fye_month` (null when that is unknown or gives `FY` for a 10-Q).
4. **Wording.** The markers state facts ("Q1 report filed 2026-03-31", "guidance reaffirmed, 8-K"), never causes. The replay keeps its
   "recomputed, not shown at the time" label.
5. The fields carry no consensus or price value (ADR-0041) and nothing of a held-out claim beyond what the API already serves (its
   `verdict.resolved_at` and `actual.fact_accession`); no model reads them (AGENTS.md section 5).

## Consequences

- **Limits of option 2, stated in the contract and on the page.**
  - Reports are missed when no served claim of the company cites them: a 10-Q in which the extractor found no forward-looking
    statement is not in `filings.parquet`, and its XBRL facts appear only once a claim resolves on them. Measured on the deployed API
    on 2026-12-15 (`docs/evidence/ms5/dynamic_events/`): both claims of the blog example get all three 2026 quarters, on the dates the
    blog evidence lists (McCormick 2026-03-31, 06-25, 10-01, each with the guidance reaffirmed in the 8-K and the 10-Q; Pegasystems
    2026-04-21, 07-21, 10-20, its 10-Qs carrying other claims). Across all live claims it is far from complete: of the 603 live claims
    with a dynamic probability, 562 have at least one fiscal quarter whose report was due in their window (quarter end plus 45 days,
    from `fye_month`); for 148 of them (26%) no report is found, for 239 (43%) every due report is, and 845 of the 1,280 due reports
    (66%) are found (an estimate: the 45-day rule is a stand-in for the true filing dates). The page says in its caption that a report
    without an extracted claim is not marked, and says when a claim has no event in the served data. Option 1 would close this gap.
  - Dates are filing dates; the model's quarters are dated by the XBRL facts' known date, which can differ (for most filers the same day).
  - Guidance is matched on the extracted magnitude (`op`, `value`, `low`, `high`, `unit`), not on the resolver's `guided_low` /
    `guided_high` and `quantity` that `mention_table()` reads, which the bundle does not keep. Unscorable mentions are left out, as
    `mention_table()` leaves out rows without both bounds.
- api: `src/api/main.py` (`CONTRACT_VERSION` 1.6.0, `_events`), `docs/api/openapi.yaml`, `docs/api/README.md`, `src/api/README.md`, tests.
  frontend: `types.ts`, `lib/history.ts`, `ProbabilityHistory.tsx` (vertical ticks and labels, the event in the hover readout, a table).
  predict and the bundle are unchanged.
- **Follow-up (a suggestion, not decided):** option 1 later, so the markers are exactly what the model read: `serve.py dynamic` writes
  an `events` column, the bundle passes it through, and the API serves it in the same shape instead of deriving it. The frontend does
  not change. It needs a serving run and a bundle redeploy by someone with bucket access (juyuanjuyuan).

## Rollback plan

Revert the PR: the API drops `events` and the frontend ignores a missing `events` (it treats it as empty, as for an API before 1.6.0).
No data to remove.

# ADR-0020: D25, add 300 companies drawn by a fixed rule to the 50

- Status: accepted 2026-10-29, amended 2026-10-29 (two CIKs corrected, see Amendments; it changes AGENTS.md sections 5 and 6 in the same PR, which needs a reviewer other than the author)
- Date: 2026-10-29
- Raised by: ewu18 (D25, 2026-10-19, roadmap change log); rule and list by longtimenos (`docs/worklog/longtimenos/1028.md`, `1029.md`,
  PR #77); written by juyuanjuyuan (D25 owner) in `docs/worklog/juyuanjuyuan/1029.md`
- Decided by: the team, 2026-10-29 (add the 300 of PR #77); the owner's answers of the same day, relayed by juyuanjuyuan in the agent
  session, for everything under Decision items 3 to 9
- Related: ADR-0017 (pipeline standing rules; A3 amended here), ADR-0015 (LLM baseline on the held-out test), ADR-0019 (process
  part 2), ADR-0003 (CRSP)

## Context

- Almost all guidance of the 50 largest Nasdaq companies of 2015 is met: 88.8 % of development claims and 168 of 174 held-out claims
  (roadmap D25 row; `docs/evidence/ms2/outcome_baselines_dev.md`). Few misses leave little to learn from or evaluate on.
- ADR-0017 F1: people fix the selection rule in advance; code builds the list; merging the PR that adds the list starts the pipeline.
- longtimenos fixed the rule on 2026-10-28/29 without looking at any claim or outcome and drew the list with `scripts/d25_draw.py`
  (PR #77, merged 2026-10-29): `data/universe/d25/added.csv`, 300 companies, sha256 `4fc3d93b...baf6`, rerun byte-identical. The rule and
  its history are in `data/universe/d25/README.md`.
- The owner answered on 2026-10-28 that added companies are treated as the 50 are (STATUS open decision 12).
- Until this ADR, AGENTS.md section 5 fixes the universe at the 50, so nothing of the 300 may be ingested.

## Options

1. Keep the 50. Rejected: the reason D25 was raised stays.
2. The first list of PR #77 (USD 500M floor, cap-weighted draw within each industry). Replaced by longtimenos on 2026-10-29: median market
   cap USD 13.8B and 19 near-certain mega caps; it would add misses in count but probably not lower the fulfillment rate.
3. **The final rule of PR #77**: as of 2015-12-31, US common stock with a primary listing on NYSE, Nasdaq or NYSE American and market cap
   >= USD 100M; delisted companies and financials kept; a CIK and a 2016 10-K/10-Q required; FF12 places in proportion to eligible market
   cap; a simple random sample within each industry (seed 20261028); exact inclusion probabilities.
4. Wait for ewu18's size probe (draft PR #75) before choosing. Not taken: the team decided on 2026-10-29 without it, to keep the MS3 date.

## Decision

**Option 3.** The universe is the 50 (`data/universe/universe.csv` included rows, `universe_ingest.csv`) plus the 300 of
`data/universe/d25/added.csv`: 350 companies, keyed by CIK.

1. **Lists.** `universe.csv`, `universe_ingest.csv` and `d25/added.csv` are not edited (`d25_draw.py` excludes the 50 by reading
   `universe_ingest.csv`). Ingest reads `data/universe/universe_ingest_all.csv` (`cik,ticker`: the 50, then the 300 with `ticker_2015` as the
   label), which `scripts/universe_lists.py` builds from the two lists (`--check` compares the committed file with the code). The list of
   PR #77 is the universe builder of ADR-0017 F1 for this addition: no other builder is written.
2. **Same treatment as the 50.** The same issue-date split (development before 2025-01-01, held-out test from 2025-01-01) and purge, the
   same held-out use, and the ADR-0015 baseline scored the same way on the added companies' held-out claims. That scoring is a held-out use
   with Vertex spend (AGENTS.md 6.3, 6.6): it runs in M4-02, with a cap set then, not in MS3.
3. **Reporting.** Results are shown in three columns: the 50; the 300 weighted by `inclusion_prob` (inverse-probability weights, so the
   300 stand for the frame of 2,864 eligible companies); and the 350 unweighted, for reference only, because the 50 were not sampled and
   cannot be weighted. The existing ADR-0015 numbers stay labelled as the 50-company run (longtimenos' two requests in PR #77). How
   training uses the weights is decided by the M3-04 team (every M3-04 decision is a team decision, 2026-10-29). No single company-level
   score, as before (AGENTS.md section 5).
4. **Schedule.** The 300 are in MS3 (due 2026-11-12): their labels are meant to reach the M3-04 training set before the 2026-11-09 code
   freeze. Order: merge this ADR -> one operator (juyuanjuyuan) ingests all 350 (`edgar-v0.5`, idempotent, so the 50 only get their new
   filings) and runs the audit stage -> `process` part 2 (ADR-0019; built by the same operator in parallel with ingest) and a new processed
   run -> the claims below -> one resolve run over all companies.
5. **Extraction claims (ADR-0017 A1).** Run id `ext_doc_v1_d25`: the frozen `ext_doc_v1` model, prompts, examples and runner settings
   (`runner.workers` stays 1: the 5-hour usage window, not the call rate, is what limits a claimant). No runner change.
   - The 300, by company count, evenly over juyuanjuyuan, longtimenos, ewu18 and paranxia919: **75 each**, listed in
     `data/extraction/claims_d25.csv` and built by `scripts/universe_lists.py` (rows by FF12 industry, a seeded order of the four handles,
     row i to handle i mod 4; within every industry the counts differ by at most one).
   - emilyyyliuu (a smaller usage plan): the in-scope filings of the 50 in the new processed run that `ext_doc_v1` did not extract (the
     61 release-scan 8-Ks of ADR-0018 and the filings accepted after 2026-10-02), about 100 filings, within ADR-0017 A4.
   - After the new processed run, the coordinator (juyuanjuyuan) turns the claims into the runner's shard file (one shard per person,
     accession lists from the processed run) and `src/extract/config` for `ext_doc_v1_d25` in a PR, and each claimant runs their shard
     with the existing runbook (`docs/extraction/shard_runbook.md`).
   - The school accounts have a 5-hour usage window and no weekly limit; the runner's auto-resume covers it. Claimants set
     `DISABLE_AUTOUPDATER=1` so a CLI auto-update does not break a running shard (ewu18's shard 3 of `ext_doc_v1` restarted 7 times).
   - Upload: create-only to `gs://claimledger/extractions/ext_doc_v1_d25/` (ADR-0017 C1); `upload.approved_by` is juyuanjuyuan (bucket owner).
6. **Cap per added company: USD 40 at list price** (ADR-0017 A3 said 25; the owner raised it on 2026-10-29). The `ext_doc_v1` average
   was about USD 17 per company, but long 10-Ks (banks are 72 of the 300) can pass 25. The runner does not check it: the claimant's agent
   sums the reported cost per company from the per-filing outputs while the shard runs and tells juyuanjuyuan about a company that passes
   40; the other companies continue, and skipping the rest of that company's filings is a shard-list change in a PR.
7. **CRSP for the 300.** longtimenos fetches them into `raw/crsp/` under the same licence and rules as the 50 (ADR-0003), asked by the owner.
8. **`process` read budget.** `fetch_raw`'s GCS read budget becomes 80 GB and counts only objects still to download (the owner as bucket
   owner, AGENTS.md 6.3); implemented in the ADR-0019 part 2 PR. The 50 needed about 8 GB of `raw/`; 350 are expected around 50 GB (not measured).
9. **Not waited for:** ewu18's size probe (draft PR #75). If the team ever changes the rule because of it, the script is rerun under a
   new ADR; the list is never edited by hand.

## Consequences

- **AGENTS.md (this PR):** section 5 names the 50 plus the 300; section 6 item 3 says USD 40 per added company. ADR-0017's status line
  points here for A3.
- **Ingest:** `--universe-csv data/universe/universe_ingest_all.csv`. The 300 take several hours of SEC requests at the default 5/s
  (dry run first; the count is reported in the run's entry).
- **Process (ADR-0019 part 2):** it must read the 300 too. `dim_company` gets rows for companies that have no `universe.csv` row (no
  Nasdaq rank or 2015 snapshot market cap); the new columns (for example the source list, FF12 and `inclusion_prob`) and any column that
  becomes nullable are a contract change for `extract`, `resolve` and `api`, written in the `process` README in that PR with the owners
  tagged. ADR-0017 D2 (a gate failure stops only that company) matters more with 300 companies whose filings nobody has read.
- **Audit stage:** `--ciks all` already covers every CIK under `raw/edgar/`; its expectations come from the new raw state (ADR-0017 D1).
- **Extraction:** about 24,000 filings estimated for the 300 (80 per company as for the 50; small and delisted companies may have
  fewer), about 6,000 per claimant, roughly 45-60 hours of calls each at one worker.
- **Resolve, predict, api:** labels for 350 companies; financials' revenue concepts may give more `indeterminate` verdicts (no imputation).
  The held-out set grows; M4-02 scores it.
- **Shared record (AGENTS.md section 9, this PR):** roadmap D25 and D5 rows and change log; M3-01, M3-02, M3-04, M4-02, M5-04, M2-09;
  the MS3 index; STATUS; `data_versions.yaml` (universe layer); `data/universe/README.md`.

## Rollback plan

Remove the 300 from `universe_ingest_all.csv` (ingest stops fetching them), return AGENTS.md sections 5 and 6 to the 50 in a reviewed PR,
and mark this ADR `superseded`. Objects already written stay (create-only); every downstream row carries its CIK, so results can be
restricted to the 50 again.

## Amendments

### 2026-10-29: two CIKs of `added.csv` corrected (longtimenos)

- **Found:** after this ADR merged, while the ingest of PR #82 was running (stopped by juyuanjuyuan at the owner's request after 79 of 350
  companies; neither CIK below had been written). `comp.company.cik`, the CIK source of the draw, is today's CIK; for two drawn companies it
  is the filer that later took the name:
  | PERMNO | `ticker_2015` | Drawn CIK (another filer) | Corrected CIK |
  |---|---|---|---|
  | 10375 | TCB | 0000019612 (Chemical Financial) | 0000814184 (TCF Financial) |
  | 83815 | DCOM | 0000846617 (Bridge Bancorp) | 0001005409 (Dime Community Bancshares) |
  All 300 CIKs were checked against their SEC names in 2015-2016; the other 30 name differences are renames.
- **Decision (longtimenos, rule author, 2026-10-29; option A):** keep the adopted list and correct only these two CIKs, in
  `data/universe/d25/cik_corrections.csv`, applied by `scripts/d25_draw.py` after the draw. The drawn companies (by PERMNO) and their
  `inclusion_prob` do not change; `universe_ingest_all.csv` and `claims_d25.csv` are rebuilt by `scripts/universe_lists.py` (only the two
  CIKs change; the claimants stay paranxia919 for TCB and ewu18 for DCOM). `added.csv` sha256 `4fc3d93b...baf6` -> `2c1071a6...0021`.
- **Rejected:** the redraw on the PR #77 branch (CUSIP CIK links valid on 2015-12-31 for the whole frame, list `7b7f73cd...7f52`, pushed after
  #77 merged). It replaces 256 of the 300 companies and the 28 added companies already ingested, for a frame difference at the edge
  (about 17 wrong CIKs among about 2,900 eligible companies). Its known limit is recorded in `data/universe/d25/README.md`.

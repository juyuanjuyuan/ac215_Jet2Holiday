# Project status

The shared board. **Read it at the start of every task; update your rows in the same PR that changes them.**
Facts carry an "as of" date. Bucket counts can go stale: verify with `gcloud storage ls gs://claimledger/...` before relying on them.
Seeded 2026-10-03 from the repo and the owner's local audit notes. As of 2026-10-08, the owner approved sharing the selected `ingest_outputs/` bundle including the SEC User-Agent contact in private-repository PR #4; ignored local data remains local.

## Stages

Owner = who may change that stage's directory without coordination (AGENTS.md section 3). `TBD` rows are unassigned: assign at the next team sync.

| Stage | Where | Owner | State (as of 2026-10-03) | Latest work log entry |
|---|---|---|---|---|
| universe | `data/universe/` | juyuan | done 2026-09-25: 50 companies included, 135 examined (see caveat 9 on how it differs from the proposal wording) | |
| ingest (`raw/`) | `src/ingest/` | juyuan | done 2026-09-29: 4,192 objects, 0 failures; 2026-10-10: 3 later filings added (4,195 objects). v0.3 source merged to `main` in PR #2 | `docs/worklog/juyuan/0928.md#ingest-edgar-filings-into-raw-pilot-2026-09-28-full-run-2026-09-29` |
| market and industry data (`raw/kenfrench/`, `raw/crsp/`) | `src/ingest/ingest_market.py`, `tests/ingest/` | longtimenos | 2026-10-09: Ken French SIC industry maps and daily factors in `raw/kenfrench/` (6 objects). 2026-10-14: CRSP daily, security-info and delisting files for all 50 companies in `raw/crsp/` (151 objects, 49.2 MB, daily data 2015-01-02 to 2026-06-30, WRDS schema `crsp_q_stock`); reviewed CIK-PERMNO links in `src/ingest/config/crsp_links.csv`. Source decision ADR-0003 (proposed) | `docs/worklog/longtimenos/1009.md#market-and-industry-data-into-raw-crsp-daily-prices-via-wrds-sec-sic--ken-french-industry-maps-fama-french-daily-factors` |
| raw audit | `ingest_outputs/audit/` (selected reports, scripts and 6 inputs tracked under ADR-0001; bulky evidence stays local) | juyuan | done 2026-09-29, report finalised 2026-10-01: raw is byte-faithful; R7 (t0) fails, R4/R8/R9 partial. Final bucket re-listing **not run** | `docs/worklog/juyuan/0929.md#independent-audit-of-gsclaimledgerraw` |
| process (`processed/`) | `src/process/`, `tests/process/` | juyuan | built 2026-10-02, current run `proc_20261002_r2`. Code/tests merged to `main` in PR #2. 2026-10-08 revenue-concept audit is in PR #3; production selection remains unchanged | `docs/worklog/juyuan/1002.md#build-and-publish-processed-run-proc_20261002_r2`, `docs/worklog/juyuan/1008.md#audit-revenue-concept-selection-in-proc_20261002_r2` |
| seed annotation (M2-04 examples and audit) | `gs://claimledger/annotations/seed_v0/`; `data/annotation/`, `docs/annotation/`, `src/extract/annotate/` | longtimenos | 500 candidate sentences published, labels empty. 2026-10-10 (PR 24): guideline v1, label set, frozen manifest `m2_04_v1` (188 rows: 30 prompt examples, 40 development audit, 110 final audit, 8 guideline; pre-2025 only, accession-disjoint; 125 sentences per annotator), export/import/adjudication/report tools. **Nobody has labelled yet**; two annotators needed | `docs/worklog/longtimenos/1010.md` |
| extract (LLM few-shot preprocessing) | `src/extract/` (proposed) | longtimenos | 2026-10-09: versioned few-shot inference, schema v0, B0/B1 quality checks and batch runner planned in M2-05/M3-02. 2026-10-10: schema v0 + validator + ADR-0004 (proposed) in PR 23 (M2-05.2); no extractor on main; B0/B1 code only on the unmerged branch `longtimenos/extract-m2-05-baseline-models` | `docs/worklog/juyuanjuyuan/1009.md`, ADR-0005 |
| resolve (XBRL verdicts, tiers) | `src/resolve/` | TBD | 2026-10-10: **skeleton only** (M2-01): reads the sample tables, writes `stage_status.json`, resolves nothing; image built and run in the sample stack. The resolver is M2-06 (no owner) | `docs/worklog/juyuan/1010.md` |
| predict (only learned task; numerical outcome + uncertainty) | `src/predict/` (proposed) | TBD | 2026-10-09 plan: ordinary LLM on structured claims as MS2 baseline (M2-09); trained outcome predictor in MS3. Labels are later first-reported XBRL actuals. No runs implemented by this docs change | `docs/worklog/juyuanjuyuan/1009.md`, ADR-0005 |
| explain (LLM + RAG explanation of each probability; standard goal) | `src/explain/` (proposed) | TBD | 2026-10-15: planned as M4-10 (ADR-0008, proposed); not started. D19 picks generator, embeddings, index and call cap by 2026-11-10; the explanation schema must be in the API v2 freeze (2026-11-17) | |
| recommend (ultimate goal, stretch: fine-tuned LLM investment recommendation) | `src/recommend/` (proposed) | TBD | 2026-10-15: planned as M5-09; not started and not required by the course deadline. Nothing runs before D20 (framing vs "not investment advice"), D21 (macro data source; **no macro data in the bucket**) and D22 (fine-tuning) | |
| selection correction (IPW, bounds) | proposed | TBD | not started | |
| trading test | proposed | TBD | not started (core in one proposal version, extension goal in the other) | |
| api / frontend | `src/api/`, `src/frontend/` | TBD | 2026-10-10: **skeletons only** (M2-01): `/health` and `/version`, an nginx placeholder page on :3000 that calls them; images built and run in the sample stack (healthy). Endpoints and pages are M2-07 (no owner) | `docs/worklog/juyuan/1010.md` |
| MLOps (CI, DVC, tracker, GKE) | `.github/`, stage Dockerfiles | TBD | only the `worklog-check` workflow exists (added by juyuan as `plan-check`, renamed 2026-10-08); DVC not used (ADR-0002). Data versions (M2-02, longtimenos, done 2026-10-10): `data_versions.yaml`, definitions in `docs/data-versioning.md`, the per-container table in `docs/pipeline.md`; the `DATA_VERSION` start-up line is wired (seen on 2026-10-10 for resolve, api, frontend, ingest-edgar, ingest-market and process). 2026-10-10 (M2-01, juyuan, in progress): Dockerfiles for ingest, process, resolve, api, frontend, `docker-compose.yml`, `Makefile`, `scripts/make_sample.py`, `deploy/`; `data/sample/` built and committed (first five companies of r2, 7.5 MB); `make run` (sample profile) ran green on the owner's Mac, which is not a clean clone; all six images are built (`linux/arm64`; five also once for `linux/amd64` under emulation) and `ingest` and `process` were started with `--help`, then ran once in `make run-full`: **`make run-full` ran once on 2026-10-10 (ingest `--dry-run`; `process --stage all` reproduced the `proc_20261002_r2` tables; peak memory: see `docs/pipeline.md`; `would_create: 130` from the ingest dry run is explained and confirmed: 127 daily snapshots plus 3 filings accepted after the raw run), no clean-machine cold run** (details: `docs/pipeline.md` "Build state" and "Known gaps"). Evidence files in `docs/evidence/ms2/` (2026-10-10): `instances.png` (M2-03.4), `run.log` (fresh local clone, no-cache rebuild, `make run` exit 0, emulated amd64 stack; not a clean machine), `build_log.md`, `run_full.log` and `run_full_check.md`, `sample_trace.md` (links 2, 3, 5, 6 missing). Docker Desktop 4.90.0 engine runs on the owner's Mac (verified 2026-10-09), setup guide: `docs/setup.md`; second Docker host (`longtimenos`, Docker Desktop 4.91.0) verified 2026-10-09 | `docs/worklog/juyuan/1003.md#add-a-remote-multi-agent-collaboration-framework`, `docs/worklog/juyuan/1009.md#m2-03-local-docker-environment-setup-documentation-second-docker-host`, `docs/worklog/longtimenos/1009.md#m2-033-verify-docker-and-bucket-access-on-the-second-host-brian-fans-mac`, `docs/worklog/longtimenos/1009.md` (entry "M2-02: record the data version ...") |

## Course milestones and plans (scope updated 2026-10-09)

The roadmap is `docs/plans/README.md`; the detailed plans are `docs/plans/milestone2/` ... `milestone5/` (34 plan files including M2-09, M4-10 and M5-09; M2-01 is `in-progress` since 2026-10-10; M2-03 is `done` since 2026-10-10 (all tasks `done` except the optional M2-03.5, cut); M2-02 is `done` since 2026-10-10; M2-04 is `in-progress` since 2026-10-10 (owner longtimenos); the other 30 are `proposed`; M2-03 was audited by its owner and M2-02 by its new owner, longtimenos).
Project goals as of 2026-10-15 ([ADR-0008](decisions/ADR-0008-explanation-and-recommendation-goals.md), proposed):
- **Core:** the trained outcome predictor (unchanged).
- **Standard goal:** an LLM + RAG explanation of every probability the app shows (M4-10, MS4).
- **Ultimate goal (stretch, may continue after the course):** an LLM fine-tuned on the probability, stock data up to t0 and macro data at t0 to give an investment recommendation (M5-09). It conflicts with "not investment advice" in AGENTS.md section 5; D20 decides, and AGENTS.md is unchanged.
Rule: roadmap and detailed plans change together (AGENTS.md section 9). Course dates from the course pages: MS2 2026-10-20, MS3 2026-11-12, MS4 2026-12-01, MS5 showcase 2026-12-10 and due 2026-12-11 (10:00 PM ET).
The detailed app/API/frontend/CI/design/deployment/showcase plans explicitly carry numerical prediction targets, units and separate later XBRL actuals; M2-07 depends on the cached M2-09 baseline. Extraction remains offline few-shot preprocessing throughout these plans; serving has no mandatory live LLM call.
Decisions the plans wait on, with dates, are in the roadmap's decision register (D1-D17); the first ones are due 2026-10-10 (track, repo layout). Data versioning and the sample strategy are decided in ADR-0002, audit-file sharing in ADR-0001. ADR-0005 defines the outcome prediction task and data roles. D8 selects the trained outcome architecture; D5 covers separate inference caps. D1 needs a TF answer on whether prompt adaptation satisfies the MS2 baseline requirement.

## Data layers in `gs://claimledger/`

Current version and hash of every layer: `data_versions.yaml` (how to check: `docs/data-versioning.md`). On 2026-10-09 the digest of `raw/edgar*` recomputed from the bucket equalled r2's input digest: raw EDGAR is unchanged since r2.


- `raw/`: 499 10-K, 1,470 10-Q, 2,093 8-K (Item 2.02), 50 companyfacts snapshots, 83 submissions pages (4,195 objects; digest `d71655d8...`). Fetcher `edgar-v0.3`. Audit 2026-09-29: all 4,192 SHA-256 verified, no missing or extra filings versus SEC. On 2026-10-10 a dry run found 3 selected filings accepted after the raw run (COST 10-K 2026-10-07, REGN 8-K 2.02 2026-10-06, TSLA 8-K 2.02 2026-10-02); for the selected kinds (10-K, 10-Q, 8-K Item 2.02, since 2016-01-01) the SEC index listed exactly these 3 more than `raw/`. They were added the same day, create-only, filings only (no snapshots): `docs/evidence/ms2/raw_add_3_filings.log`. `proc_20261002_r2` was built from the 4,192-object state (layer `raw_edgar_r2` in `data_versions.yaml`) and has not read them; a processed run that includes them needs a new run id.
- `processed/proc_20261002_r2/`: 4,193 objects, **current**. 34 gates passed, 68 tests passed on the owner's machine, rerun byte-identical. `proc_20261002_r1` is **superseded** (a `fin_periods` bug split one period into two `ambiguous` ones); it still sits in the bucket and only a human may delete it.
- `raw/kenfrench/` (since 2026-10-09, ADR-0003): `siccodes/2026-10-09/` Siccodes12/48/49 and `factors-daily/2026-10-09/` FF3, FF5 (2x3) and momentum, daily, through 2026-08-31 (CRSP 202608 vintage). 6 objects, 433,764 bytes. Fetcher `market-v0.1`.
- `raw/crsp/` (since 2026-10-14, ADR-0003, licensed): `{cik10}/2026-10-14/` daily (CIZ `dsf_v2`), security-info history and delisting CSVs per company, plus `_links/2026-10-14/crsp_links.csv`. 151 objects, 49,239,399 bytes, digest `e1b171a1...` (`data_versions.yaml` layer `raw_crsp`). Daily data 2015-01-02 to 2026-06-30 from the quarterly vintage `crsp_q_stock` (the annual `crsp` schema ends 2025-12-31). Delisted or acquired: CELG 2019-11, ESRX 2018-12, FOXA 2019-03-20 (Disney; Fox Corp prices not included), YHOO 2017-06 (Altaba excluded), ALXN 2021-07, CERN 2022-06, ATVI 2023-10, DISH 2024-01, WBA 2025-08. Not read by any stage yet.
- `annotations/seed_v0/seed_candidates.jsonl`: 500 sentences, empty labels. Created by the r1 upload (its metadata says `proc_20261002_r1`); r2 produced the identical file (`exists_same`).
- `pilot/`: 449 objects for 5 tickers. Stale (has META/GOOGL labels, NVDA is outside the universe). Do not mix with `raw/`. Deletion pending the owner.

## Known data caveats (read before building on these layers)

Source: `ingest_outputs/audit/audit_report.md` (2026-09-29) and `ingest_outputs/process_report_en.md` (2026-10-02).

1. **`published_at` timezone.** True UTC for 41 companies, but Eastern wall-clock time wrongly labelled `Z` for 9: ALXN, ATVI, CELG, CERN, DISH, ESRX, FOXA, SIRI, WBA (457 filings: 215 8-K, 242 10-K/10-Q). Using it as `t0` is 4-5 hours too early, which is look-ahead. Handled in `processed/` through `src/process/config/t0_overrides.yaml`. SEC's live API returns the same wrong strings.
2. **Earnings 8-Ks outside Item 2.02 are not in `raw/`.** Known misses: SIRI 0000908937-21-000019/-000027/-000033, BIIB 0000875045-19-000038, CMCSA 0001104659-18-047181, ORLY 0000898173-19-000146, AMAT 0000006951-24-000017. AAL's guidance "Investor Relations Update" 8-Ks (Item 7.01) are also not stored. Fixing it means a re-ingest.
3. **YHOO.** The CIK becomes Altaba in mid-2017: only 6 of its 24 8-K 2.02 filings are Yahoo earnings releases (up to 2017-04-18). The 10-Q of 2017-05-09 is `in_scope=false`.
4. **DISH** has 1 8-K 2.02 in ten years. The audit did not reproduce the ingest report's explanation ("earnings under 7.01/8.01"): DISH appears to have no earnings 8-Ks.
5. **Exhibit types vary.** Earnings exhibits are not always `EX-99.1` (`EX-99`, `EX-99.01`, `EX-1`, `EX-95.1`); 27 8-K 2.02 have no exhibit. Do not match on the string `EX-99.1`.
6. **Injected script and SGML wrappers.** Every 10-K/10-Q primary document has an SEC-CDN `<script>` before `</body>` (daily-rotating path), so the same filing hashes differently by fetch day; 667 pre-2019 documents are wrapped in SGML `<DOCUMENT>`. Both are stripped in `processed/`.
7. **Gross margin** cannot be resolved from companyfacts for 16 companies (AAL ATVI CHTR CMCSA CME CTSH FISV FOXA INTU PCLN PYPL REGN SBUX SIRI TMUS YHOO). `processed/` finds 15 of 16 overall-unresolvable (SIRI resolvable from 2019, DISH not).
8. **Revenue concept** switches at the 2018 standard for 31 companies. A second, unrelated cause of a negative derived Q4 exists: MDLZ FY2012 (-$4.27B) subtracts a pre-spin-off 9M YTD from a recast FY (first-reported values on different bases; pre-window, not adjudicated). MD&A uses non-"Item 7" layouts for INTC, ILMN, TSLA, DISH.
9. **The universe is not literally "Nasdaq-100 constituents".** Both proposals say "the 50 largest US companies among Nasdaq-100 constituents as of December 2015". `data/universe/` is the 50 largest **Nasdaq-listed US companies** from the 2015-12-09 Nasdaq list (not limited to the Nasdaq-100; 49 of the 50 are Nasdaq-100 members, CME is not), with a boundary recompute at 2015-12-31 (INCY kept over ISRG). Window starts 2016-01-01, not 2015. Align the proposal wording or the universe; do not change the universe silently (AGENTS.md section 6).
10. **Sentence features are heuristics with no human evaluation.** `pre_tier`, direction, horizon and FLS cues in `processed/` are rule-based; tier 1 contains many non-guidance "estimate/will" sentences. 8-K release text is all `EX-99.*` merged (slides and supplement tables included). Treat them as candidate generators, not labels.
   - **Outlook tables are not flagged** (2026-10-13, two-document trial, `docs/evidence/ms2/doc_level_trial.md`): in INTC `0000050863-19-000028` none of the `press_release_outlook` table rows (Q4/full-year revenue, capex, EPS, ...) is `is_candidate_fls`, so the seed set and the M2-04 audit frame cannot contain such rows. Across `processed/proc_20261002_r2`: 17,581 outlook-section table rows in 1,073 filings, 13.1% flagged (outlook paragraphs: 55.9%). Not every row is a claim, so the number of missed claims is not measured.

11. **Market and industry data (ADR-0003).**
   - PR #13 follow-up (2026-10-09, `market-v0.2`): CRSP links preserve disjoint validity intervals; only overlapping/adjacent segments merge.
     Reviews are matched by CIK, PERMNO and both interval dates. Regenerate any `market-v0.1` link table and review newly split rows before fetching.
     Raw stock histories still require downstream filtering by accepted intervals. WRDS has not been exercised; blank-row approvals remain a separate known issue.
   - CRSP rows are licensed (Harvard WRDS). Keep them out of git, images, public artifacts and the app; publish derived statistics only.
   - Ken French files are revised in place, so cite the snapshot date.
   - Current SEC SIC maps 49 of 50 companies to an FF12/FF49 industry. YHOO's CIK (now Altaba) has no SIC; CRSP's historical SIC is now in `raw/crsp/` (security-info files). SIC from SEC submissions is the current code, not the 2016 one.
   - No price source exists yet: the free Yahoo API misses 9 delisted companies and returns the wrong security for FOXA and PCLN (probe 2026-10-09).

## Shared work and review state (verified 2026-10-10)

The production rule and published `proc_20261002_r2` remain unchanged. The selected report bundle is tracked on main (commit `3d5d80d`, merged in PR #4) under the owner's ADR-0001 sharing approval. No extraction implementation is merged on main; the current plans specify its inference and audit tasks.

| Item | State | Why it matters | Record |
|---|---|---|---|
| Current outcome prediction plans | [PR #16](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/pull/16), open for review | 32 current plans; descriptive filenames and current task identifiers; structured claim/t0 inputs and XBRL actual labels; M2-02 ownership/progress synchronized with merged PR #15; D1/D8 remain open | `docs/worklog/juyuanjuyuan/1009.md`, `docs/worklog/juyuanjuyuan/1010.md`, ADR-0005 |
| Revenue-concept audit changes | merged in PR #3 (`728c856`) | audit found four wrong periods, all CHTR FY2022-25; no production rule selected | `docs/worklog/juyuan/1008.md#audit-revenue-concept-selection-in-proc_20261002_r2` |
| Selected reports and scripts in `ingest_outputs/` (58 tracked files) | available on main; owner approved sharing the SEC User-Agent contact in 8 files in this private repository | the six audit inputs are needed to reproduce `src/process` without a local bucket fetch | `docs/worklog/juyuan/1003.md#share-selected-ingest_outputs-files-through-git`, ADR-0001 |
| Local-only data in `ingest_outputs/` | stays ignored | `raw_cache/` 8 GB and `processed_local/` 2.5 GB (rebuilt by code), `full/` and `pilot/` scratch, 12 MB of bulky audit evidence | |

Documentation updates use a task branch and a reviewed PR. No direct pushes to main.

## Open decisions (need a team or human decision; record each as an ADR)

Left open by the owner on 2026-10-02; the code follows the literal rules for now. Evidence and proposed fixes for 1-5 are in `docs/worklog/juyuan/1002.md#build-and-publish-processed-run-proc_20261002_r2`.

1. Revenue-concept priority order picks a partial concept for CHTR FY2022-25 10-Ks. Currently flagged `revenue_concept_suspect` and kept out of `as_of`. **Audit 2026-10-08** (`docs/worklog/juyuan/1008.md#audit-revenue-concept-selection-in-proc_20261002_r2`): of 129 flagged periods, 51 could be read against the filing text and 4 are wrong, all these CHTR 10-Ks; 0 wrong in 100 random non-flagged controls (95% upper bound 3.7%); one 0.2% near-miss (CELG Q1 2018, net product sales instead of total revenue); 78 flagged periods (77 first reported before 2016, 1 unreadable) could not be adjudicated. Candidate rules simulated on all of r2: a guard that uses the largest *priority* concept when the chosen one is < 90% of it, or a CHTR-only override, change exactly the 8 CHTR rows; a global `Revenues`-first order changes 254 periods (245 by <= 0.1%); a guard over the broad Revenue/Sales name set is worse than nothing. No rule adopted. Stage 2 = change `revenue_rules.PRODUCTION`, then remove the `xfail` in `tests/process/test_revenue_rules.py`; a new run id is needed to publish.
2. Gross-margin "overall unresolvable" set (15 of 16, SIRI resolvable, DISH not). Confirm.
3. `level_guidance_flag`: numeric range or level guidance without a direction word is `pre_tier` 0 (2,051 sentences). Confirm or add a rule.
4. D7 checks gate only periods first reported on or after 2016-01-01. Confirm.
5. YHOO 10-Q of 2017-05-09 is `in_scope=false`. Confirm.
6. Outcome architecture, inference provider/caps and MS2 TF adaptation interpretation remain open under D8, D5 and D1. See `docs/requirements/README.md` and the roadmap for current implementation choices.
7. Goals added 2026-10-15 (ADR-0008, proposed, needs a teammate's agreement):
   - D19, the explanation stack (by 2026-11-10);
   - D20, the framing of the recommendation stretch against AGENTS.md section 5 and the team proposal's "give no investment advice" (by 2026-11-17);
   - D21, the macro data source, a new data source (by 2026-11-24);
   - D22, fine-tuning: base model, compute and CRSP licence (by 2026-11-24).

## Reproducibility gaps (a teammate cannot fully reproduce today)

- The six audit inputs (`AUDIT_FILES` in `src/process/common.py`) are tracked on main. `ingest_outputs/raw_cache/` remains gitignored and can be rebuilt with `python -m src.process.fetch_raw` (about 7.8 GB, needs bucket access).
- Not shared and staying local: `full/` (it holds third-party email addresses scraped from press releases; keep it out of git), `pilot/`, and the rest of `audit/`.
- The selected scripts and reports include the owner's SEC User-Agent contact in 8 files; the owner approved sharing these existing files in the private repository (ADR-0001). New scripts must read the contact from an environment variable rather than embedding it.
- DVC is not used (ADR-0002). Docker (as of 2026-10-10): all six images are built and the sample stack ran on the owner's Mac; `make run-full` ran once (ingest as `--dry-run`, `process` equal to r2; `docs/pipeline.md` "Full profile" and "Known gaps"). No human evaluation of the heuristic sentence features exists.
- Tests: on a machine without a local processed run, `tests/process/test_run_outputs.py` skips, so the data-level checks do not execute there.

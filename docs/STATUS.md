# Project status

The shared board. **Read it at the start of every task; update your rows in the same PR that changes them.**
Facts carry an "as of" date. Bucket counts can go stale: verify with `gcloud storage ls gs://claimledger/...` before relying on them.
Seeded 2026-10-03 from the repo and from the owner's local audit notes (the full reports are in `ingest_outputs/`, shared through git once the `.gitignore` whitelist change is committed).

## Stages

Owner = who may change that stage's directory without coordination (AGENTS.md section 3). `TBD` rows are unassigned: assign at the next team sync.

| Stage | Where | Owner | State (as of 2026-10-03) | Latest plan |
|---|---|---|---|---|
| universe | `data/universe/` | juyuan | done 2026-09-25: 50 companies included, 135 examined (see caveat 9 on how it differs from the proposal wording) | |
| ingest (`raw/`) | `src/ingest/` | juyuan | done 2026-09-29: 4,192 objects, 0 failures. **The v0.3 script that produced it is uncommitted** | `docs/plans/2026-09-28-juyuan-raw-layer-ingest.md` |
| raw audit | `ingest_outputs/audit/` (report, scripts and 6 inputs shared via git once committed; bulky evidence stays local) | juyuan | done 2026-09-29, report finalised 2026-10-01: raw is byte-faithful; R7 (t0) fails, R4/R8/R9 partial. Final bucket re-listing **not run** | `docs/plans/2026-09-29-juyuan-raw-layer-audit.md` |
| process (`processed/`) | `src/process/`, `tests/process/` | juyuan | built 2026-10-02, current run `proc_20261002_r2`. **Code not yet committed to git** | `docs/plans/2026-10-02-juyuan-processed-layer.md` |
| seed annotation | `gs://claimledger/annotations/seed_v0/` | TBD | 500 candidate sentences published, labels empty, nobody has labelled | |
| extract (span tagger, LoRA proposition generator) | `src/extract/` (proposed) | TBD | not started | |
| resolve (XBRL verdicts, tiers) | `src/resolve/` (proposed) | TBD | not started | |
| predict (quantile model + conformal) | `src/predict/` (proposed) | TBD | not started | |
| selection correction (IPW, bounds) | proposed | TBD | not started | |
| trading test | proposed | TBD | not started (core in one proposal version, extension goal in the other) | |
| api / frontend | `src/api/`, frontend (proposed) | TBD | not started | |
| MLOps (CI, DVC, tracker, GKE) | `.github/`, stage Dockerfiles | TBD | only the `plan-check` workflow exists (added by juyuan); DVC not configured; no image built | `docs/plans/2026-10-03-juyuan-agent-workflow-framework.md` |

## Data layers in `gs://claimledger/`

- `raw/`: 498 10-K, 1,470 10-Q, 2,091 8-K (Item 2.02), 50 companyfacts snapshots, 83 submissions pages. Fetcher `edgar-v0.3`. Audit 2026-09-29: all 4,192 SHA-256 verified, no missing or extra filings versus SEC.
- `processed/proc_20261002_r2/`: 4,193 objects, **current**. 34 gates passed, 68 tests passed on the owner's machine, rerun byte-identical. `proc_20261002_r1` is **superseded** (a `fin_periods` bug split one period into two `ambiguous` ones); it still sits in the bucket and only a human may delete it.
- `annotations/seed_v0/seed_candidates.jsonl`: 500 sentences, empty labels.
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
8. **Revenue concept** switches at the 2018 standard for 31 companies. MD&A uses non-"Item 7" layouts for INTC, ILMN, TSLA, DISH.
9. **The universe is not literally "Nasdaq-100 constituents".** Both proposals say "the 50 largest US companies among Nasdaq-100 constituents as of December 2015". `data/universe/` is the 50 largest **Nasdaq-listed US companies** from the 2015-12-09 Nasdaq list (not limited to the Nasdaq-100; 49 of the 50 are Nasdaq-100 members, CME is not), with a boundary recompute at 2015-12-31 (INCY kept over ISRG). Window starts 2016-01-01, not 2015. Align the proposal wording or the universe; do not change the universe silently (AGENTS.md section 6).
10. **Sentence features are heuristics with no human evaluation.** `pre_tier`, direction, horizon and FLS cues in `processed/` are rule-based; tier 1 contains many non-guidance "estimate/will" sentences. 8-K release text is all `EX-99.*` merged (slides and supplement tables included). Treat them as candidate generators, not labels.

## Unpushed work (as of 2026-10-03)

The local branch `universe-2015-nasdaq-top50` equals `origin/universe-2015-nasdaq-top50`: there are **no unpushed commits**. The unpushed work is uncommitted in the working tree:

| Item | State | Why it matters | Record |
|---|---|---|---|
| `src/ingest/ingest_edgar.py` | modified: v0.2 to v0.3 (`--universe-csv`, `load_universe`) | `raw/` was produced by v0.3; the committed v0.2 cannot ingest this universe | `docs/plans/2026-09-28-juyuan-raw-layer-ingest.md` |
| `src/process/` (about 45 files) and `tests/process/` | untracked | the whole processed layer; `proc_20261002_r2` was built from this code (working-tree sha256 `c862c099...`, git base `f206be6`) | `docs/plans/2026-10-02-juyuan-processed-layer.md` |
| `.gitignore` | modified: whitelist for `ingest_outputs/` (reports, scripts, 6 audit inputs), secret patterns | | `docs/plans/2026-10-03-juyuan-agent-workflow-framework.md` |
| `AGENTS.md`, `CLAUDE.md`, `skills/`, `docs/`, `.github/`, `scripts/`, `tests/scripts/`, `README.md` | new or modified | the collaboration framework and these records | `docs/plans/2026-10-03-juyuan-agent-workflow-framework.md`, `docs/plans/2026-10-03-juyuan-record-unpushed-work.md` |
| GCS-only work with no git footprint | done | raw ingest (2026-09-29), `processed/proc_20261002_r1` and `r2`, `annotations/seed_v0/` | the three retroactive plans above |
| Reports and scripts in `ingest_outputs/` (57 files, 2.2 MB: ingest, audit and process reports, their scripts, the 6 audit inputs `src/process` reads) | untracked until committed (the whitelist is in the uncommitted `.gitignore`) | teammates can read the evidence and rerun `src/process` | `docs/plans/2026-10-03-juyuan-share-ingest-outputs.md` |
| Local-only data in `ingest_outputs/` | stays ignored | `raw_cache/` 8 GB and `processed_local/` 2.5 GB (rebuilt by code), `full/` and `pilot/` scratch, 12 MB of bulky audit evidence | |

`origin/main` is already at `f206be6`, the same commit as this branch, so the ingest/universe layout is on GitHub's `main`. Only the **local** `main` on the owner's machine is stale (2 behind `origin/main`). Do not switch to it with uncommitted changes (its `src/ingest` layout differs); branch from the current `HEAD` instead, and fast-forward local `main` separately with `git fetch origin main:main`.

## Open decisions (need a team or human decision; record each as an ADR)

Left open by the owner on 2026-10-02; the code follows the literal rules for now. Evidence and proposed fixes for 1-5 are in `docs/plans/2026-10-02-juyuan-processed-layer.md`.

1. Revenue-concept priority order picks a partial concept for CHTR FY2022-25 10-Ks. Currently flagged `revenue_concept_suspect` and kept out of `as_of`.
2. Gross-margin "overall unresolvable" set (15 of 16, SIRI resolvable, DISH not). Confirm.
3. `level_guidance_flag`: numeric range or level guidance without a direction word is `pre_tier` 0 (2,051 sentences). Confirm or add a rule.
4. D7 checks gate only periods first reported on or after 2016-01-01. Confirm.
5. YHOO 10-Q of 2017-05-09 is `in_scope=false`. Confirm.
6. Where the proposals disagree on tooling (tracker, serving, GPU path): see `docs/requirements/README.md`.

## Reproducibility gaps (a teammate cannot fully reproduce today)

- `src/process/` and `tests/` are untracked in git (as of 2026-10-03).
- `raw/` was produced by fetcher `edgar-v0.3` (`--universe-csv`), but the committed `src/ingest/ingest_edgar.py` is still `edgar-v0.2`; the v0.3 change is uncommitted.
- `src/process` needs six audit files (`AUDIT_FILES` in `src/process/common.py`; shared through git once the whitelist is committed) and `ingest_outputs/raw_cache/` (gitignored by design; rebuild with `python -m src.process.fetch_raw`, about 7.8 GB, needs bucket access).
- Not shared and staying local: `full/` (it holds third-party email addresses scraped from press releases; keep it out of git), `pilot/`, and the rest of `audit/`.
- Shared scripts and reports contain the owner's SEC User-Agent contact (`ingest_outputs/audit/scripts/common.py` hard-codes it). A teammate running them would send requests under that contact; make it an environment variable in a separate task.
- DVC is not configured. No Docker image has been built (the process `Dockerfile` has never been run). No human evaluation of the heuristic sentence features exists.
- Tests: on a machine without a local processed run, `tests/process/test_run_outputs.py` skips, so the data-level checks do not execute there.

---
title: Build and publish the processed/ layer (src/process): cleaned text, sentence features, XBRL periods
owner: juyuan
agent: claude-code
stage: process
status: done
branch: juyuan/infra-publish-unpushed-work (PR #2)
created: 2026-10-02
updated: 2026-10-03
retroactive: true
related: [docs/plans/2026-09-28-juyuan-raw-layer-ingest.md, docs/plans/2026-09-29-juyuan-raw-layer-audit.md]
---

# Build and publish `processed/` (run `proc_20261002_r2`)

> **Retroactive record.** Written on 2026-10-03, after the work, because `docs/plans/` did not exist yet. Sources: the owner's local `ingest_outputs/process_report_en.md`
> and `process_report_zh.md` (gitignored when this was written; shared since the 2026-10-03 whitelist), `src/process/README.md`, and `git status`. Numbers are the report's; the bucket was not re-queried when this was written.

## Goal
Turn `raw/` into analysis-ready tables with code only (nothing edited by hand): cleaned filing text, MD&A location, a correct point-in-time `t0` per filing, sentence-level features for claim candidates, point-in-time XBRL period facts,
QC gates, and a 500-sentence seed set for annotation. Raw is never modified; everything is keyed by CIK.

## Context read
- The audit findings F1-F7 (`2026-09-29-juyuan-raw-layer-audit.md`) are the design input: t0 overrides for 9 CIKs, CDN-script and SGML-shell stripping, MD&A without `Item 7` reliance, exhibit parsing without `EX-99.1`, revenue per accession, YHOO truncation.
- `src/process/README.md` (the stage contract: stages, columns, feature definitions, t0 rule, XBRL rules).
- Universe wording: the task text said "Nasdaq-100 constituents on 2015-12-09, top 50 by market cap". `data/universe/universe.csv` and its README say the 50 largest **Nasdaq-listed US companies**, not limited to the Nasdaq-100 (49 of the 50 are Nasdaq-100 members; CME is not),
  ranked on the 2015-12-09 list with a boundary recompute at 2015-12-31 (INCY kept over ISRG by reviewer decision). The manifest records the universe as stated in `universe.csv`. The window starts 2016-01-01.

## Scope and non-goals
- In: stages clean (A), text (B), xbrl (C), qc (D), upload; features are rule-based and deterministic; lexicons are versioned YAML.
- Not in: any LLM call, any SEC access, human evaluation of the heuristic features, DVC, building the Docker image, deciding the open rules below.

## Plan
Steps as actually carried out (retroactive):

1. **[SIDE EFFECT, read]** `python -m src.process.fetch_raw`: pull `raw/` once into `ingest_outputs/raw_cache/` (4,192 objects, 7.806 GB), each object sha256-checked against its metadata; a read meter records every byte.
2. Implement `src/process/` (about 45 files: clean, sgml, htmltext, mdna, sections, t0, filings, segment, features, lex, horizon, numbers, fiscal, xbrl, gates, qc_checks, manifest, upload, run, plus `config/` and `lexicons/` YAML) and `tests/process/` (8 test files plus `conftest.py`).
3. Run `--stage all` (about 100 seconds), then rerun and compare (`--compare-with`).
4. **[SIDE EFFECT, write]** `--stage upload`: create-only objects under `gs://claimledger/processed/<run_id>/` and `gs://claimledger/annotations/seed_v0/seed_candidates.jsonl`.
5. Publish `proc_20261002_r1`; then found and fixed a bug (one reporting period tagged with start dates 1-7 days apart in different filings was split into two `ambiguous` periods, 38 rows, e.g. MSFT 2016Q3); republish as `proc_20261002_r2`.
6. Write the report; list what needs a decision.

## Verification
Results as reported at the time:

- 34 automated gates passed, 0 failed (groups: t0, sentence stage, reconciliation, F7/pilot pairs/rerun, t0 vs filing date, MD&A, 8-K sources, sentence offsets, XBRL, known gaps); the upload-consistency gate passed (object list plus per-object md5, via the Python client). Expected counts live in `src/process/config/expectations.yaml`. Nothing was relaxed to pass a gate.
- 68 pytest tests pass (including data-level checks against this run). Re-checked on 2026-10-03 on the owner's machine: `uv run --project src/process pytest tests -q`, 89 passed with the 21 tests added for the plan check, 0 skipped.
- A second run on the same input produced byte-identical tables and 4,059 text files.
- Environment: Python 3.13.15, pandas 3.0.6, pyarrow 25.0.1, lxml 6.1.3, numpy 2.5.3; random seed 20261002 (used only for the seed-set draw and QC samples).
- GCS bytes read: 8.29 GB (including listings and 172 `pilot/` objects used for the F7 pair check).

## Risks and open questions
Five items need a team decision (none is a gate failure; the code follows the literal rules). Record each as an ADR.
1. **Revenue concept priority picks a partial concept for CHTR** FY2022-FY2025 10-Ks (`...IncludingAssessedTax` about $0.9-1.1B vs `Revenues` about $54B in the same accession, 49-62x larger). 8 rows carry `revenue_concept_suspect = true`; derived Q4 = FY - 9M becomes about -$39B;
   `as_of()` never returns these rows, so `filing_context` is unaffected. Proposed fix: if another revenue concept in the same accession is more than 1.5x larger, use the larger.
2. **Gross-margin "overall unresolvable" set differs from audit F3 by one company on each side** (rule: under 50% of quarters since 2016 resolvable; 16 companies, 15 shared). SIRI: the audit says unresolvable but `GrossProfit` exists 2019Q1-2026Q2 (69.8% resolvable). DISH: the audit says resolvable but from 2021 only a cost concept excluding D&A exists (47.5%). Recorded as `F3-DIFF`.
3. **Level or range guidance without a direction word is `pre_tier` 0** under the literal rule, for example "Fiscal 2016 revenue expected to be in the range of $13.47 billion to $13.53 billion". 2,051 sentences (1.4% of candidate-FLS) carry `level_guidance_flag`. Counting level/range as direction is a one-condition change in `features.py` plus a rerun.
4. **D7 numeric checks gate only the study window** (periods first reported on or after 2016-01-01). Pre-2016 look-back rows have 17 quarter-sum vs YTD exceedances over 0.5% (15 involve restatements; 2 are WBA FY2015) and one gross margin outside [-1, 1] (ALXN 2012Q3, negative `CostOfRevenue`). They are listed in `qc/d7_*.csv`, not counted as failures. In window: 5 exceedances, all restatements; 0 out-of-range margins.
5. **YHOO:** with `valid_until = 2017-04-18`, the Q1'17 10-Q filed 2017-05-09 is also `in_scope = false` (plus 18 Altaba 8-Ks; 19 filings).

Not verified, do not treat as verified: semantic accuracy of the heuristic features (FLS cues, direction, horizon, `pre_tier`: no human evaluation; tier 1 contains many "estimate/will" sentences that are not guidance, the cost of recall-first rules);
Docker image (written, never built: no Docker on the machine); DVC (not configured); anything against live SEC data (t0 correctness rests on the audit plus two gates comparing against the 8-K header and the audit's EDGAR-index referee);
8-K release text is all `EX-99.*` merged (including EX-99.2/99.3 slides and tables, noise not assessed); sentences can be cut at page headers/footers in MD&A; quality of pre-2016 XBRL look-back data (COST 2009 has 2 `ambiguous` rows).
The gcloud CLI login was expired during the work; all GCS access used the Python client with Application Default Credentials and nothing was worked around.

## Progress log
- 2026-10-02  Raw cache pulled and verified; stages A-D implemented; run `proc_20261002_r1` published; period-merge bug found; fixed; `proc_20261002_r2` published; reports written (local file times: 17:00).
- 2026-10-03  This retroactive record.
- 2026-10-03  Added `src/process/` and `tests/process/` to PR #2 in commit `68e8e5c`; `UV_CACHE_DIR=/private/tmp/codex-uv-cache uv run --project src/process pytest tests -q`: 89 passed, 0 skipped. No GCS writes were made for this publication.

## Outcome
Published `gs://claimledger/processed/proc_20261002_r2/` (4,193 objects, create-only), the **current** run, and `gs://claimledger/annotations/seed_v0/seed_candidates.jsonl` (500 sentences, labels empty).
Local copy and QC: `ingest_outputs/processed_local/proc_20261002_r2/`. Code provenance: `process-0.1.0`, git base `f206be6`, working-tree sha256 `c862c09901b7d5717b9420004b3ca65335a09adb7f8eac9a55cee06a769043e2`
(this hash matches no commit until the code is committed; any later code change makes the manifest's code hash stale, so publish a new run id).

| Table | Rows | Columns |
|---|---|---|
| `dim_company` | 50 | 34 |
| `filings` | 4,059 (498 10-K, 1,470 10-Q, 2,091 8-K) | 47 |
| `fin_periods` | 5,739 (Q 3,267, FY 857, H1 YTD 819, M9 YTD 796; derived Q4 787; restated over 0.5% 274; ambiguous 2) | 40 |
| `filing_context` | 4,059 | 18 |
| `sentences` | 1,673,158 | 48 |
| `text/<cik>/<accession>.txt` | 4,059 files, 560 MB | |

Sentences: 900,907 in MD&A, 698,873 in press releases, 31,835 in press-release outlook sections, 1,541 8-K body-only, 40,002 safe harbor. Candidate forward-looking sentences: 145,546.
`pre_tier` among candidates: tier 0 127,662; tier 1 13,602; tier 2 2,072; tier 3 2,210. `t0` rule: 457 filings `et_labeled_z` (the 9 CIKs), 3,602 `utc`; 416 filings have `t0_date` different from `filing_date`, all accepted after 17:30 ET.
MD&A located in every 10-K/10-Q (no `FAILED`): 1,899 by item heading, 62 by cross-reference index (INTC, ILMN), 7 by "Narrative Analysis" (DISH, flagged reduced disclosure).
Known gaps written to `known_gaps.csv`: C1-SUSPECT 8 rows, F2 7 (earnings 8-Ks not in raw), F2-AAL 18, F2-DISH 1, F3 16, F3-DIFF 2, F6-YHOO 19.
`proc_20261002_r1` is **superseded** (its `sentences`, `filings` and seed equal r2; `fin_periods`, `filing_context`, `dim_company` differ). It is still in the bucket; only a human may delete it.

## Handoff
- Read `src/process/README.md` (the contract: stages, columns, feature definitions, t0 and XBRL rules), then `docs/STATUS.md`. Use r2, never r1.
- `src/process/` and `tests/process/` are committed in PR #2 (`68e8e5c`). Until PR #2 merges, `main` does not yet contain this code.
- Reproduce (the first two are local, the third is a **[SIDE EFFECT]** and an "ask first"): `uv run --project src/process python -m src.process.fetch_raw`; `uv run --project src/process python -m src.process.run --stage all --run-id <new id>`; `... --stage upload --run-id <new id>` only when every gate passes.
  The process stage needs the six audit files in `ingest_outputs/audit/` (shared through git by the 2026-10-03 whitelist) and `ingest_outputs/raw_cache/` (gitignored by design; `fetch_raw` rebuilds it).
- Next stages that consume this layer: annotation of the 500-sentence seed set (double annotation and kappa are in the proposal; nobody has labelled yet), then span extraction and the resolver. The resolver must use `xbrl.as_of(...)` and first-reported values.
- The five open decisions above are waiting for the team; until decided, downstream code should treat `revenue_concept_suspect` rows and `level_guidance_flag` sentences explicitly rather than silently.

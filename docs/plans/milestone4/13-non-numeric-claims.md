---
title: Non-numeric claims verified from later SEC filing text, then public web sources (ADR-0032 steps 3-4)
plan_id: M4-13
milestone: 4
stage: resolve
status: done
owner: longtimenos
reviewers: []
internal_due: 2026-11-26
depends_on: [M3-01, M3-02]
course_reqs: []
proposal_refs: ["ADR-0032 (D26): order of work, steps 3 and 4"]
created: 2026-11-12
updated: 2026-11-26
---

# M4-13 Non-numeric claims from later SEC filings and web sources

> Part of Milestone 4 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal

Claims without a magnitude whose outcome is an observable event (a deal closes, a spin-off happens, an approval or financing is obtained,
a restructuring or capital-return program is carried out, a product launches) get a verdict: first from the company's later 8-K, 10-Q and
10-K text (`verdict_source = sec_filing_text`), then from public web sources for the claims those cannot reach (`web`), each with its
evidence, in the same new label run as M4-12.

## Requirement trace

- ADR-0032 decisions 1-6, steps 3 and 4: from web sources, found evidence can fulfil or fail a claim; absence of evidence is
  `indeterminate`, never `not_fulfilled`; each web verdict keeps its link, retrieval time and content hash (no licensing rule since PR #145); the share of
  claims a source can reach is reported.
- AGENTS.md section 5: point in time (`resolved_at` = when the evidence became public), the split, purge and held-out rules.

## Current state (as of 2026-11-20)

- Size: 37,036 development statements (first issue of a company's normalised sentence; tier 0, basis GAAP or unclear, forward-looking;
  `labels_20261106_r1`). The feasibility note's 13,874 (`docs/experiments/ms3-nongaap-feasibility.md`) counts claim keys, which with no
  magnitude merge different statements of one company, class and period. By the feasibility event lexicon: 26,577 (72 %) match no event
  type, so the lexicon only stratifies samples; checkability is decided per claim.
- Pilot (exploratory, development only, nothing published): `docs/experiments/m4-13-non-numeric-pilot.md`, code
  `src/resolve/non_numeric_pilot.py`, evidence `docs/evidence/m4/non_numeric_pilot/`.
- Full development run (v3, five shards, merged and scored 2026-11-19; nothing published): `docs/experiments/m4-13-non-numeric-full.md`.
  Of 37,036 statements, 16,472 are scored (12,123 fulfilled, 4,349 not fulfilled), 9,204 indeterminate, 344 open and 11,016 not
  checkable; 875 scored ones are purged.
- Label-store input (M4-13.2, 2026-11-20): `label_store.py build --schema label_store_v5 ... --non-numeric
  docs/evidence/m4/non_numeric_pilot/v3_full` puts the decided verdicts into ADR-0042's columns (`src/resolve/README.md`). A local dry
  build on `proc_20261104_r1` sets 20,228 rows (the 16,472 statements and 3,756 other mentions); 1,186 of them are purged. The first label
  run with them is `labels_20261120_r5` (M4-13.6, 2026-11-20).
- Related: M4-11 links later filings to a claim for its dynamic features; the linkage can be shared.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M4-13.1 | Method spec per event type: what counts as done or not done, the window after the claim's target date, which later filings are read; start with the types later filings state explicitly (deal closings, spin-offs, approvals, financing) | spec | none | done: the method is fixed in the frozen v3 configuration `src/resolve/config/non_numeric_v3.yaml` (deadline windows, which later filings and sections are read, the web step for the nine event strata) and its prompts `src/resolve/prompts/non_numeric_sec_v3.md` (checkable or not, event and deadline, done / not done from the later sentences) and `non_numeric_web_v2.md`; our code gives the verdict; method write-up `docs/experiments/m4-13-non-numeric-pilot.md` |
| M4-13.2 | Label-store schema v2, agreed with M4-12 (`verdict_source`, evidence, `resolved_at`) | shared with M4-12.2 | none | done: ADR-0042's columns (`label_store_v5`, M4-12.2, PR #181) plus the builder input `--non-numeric <run dir>` (`source_verdicts.load_non_numeric` / `apply_non_numeric`): decided verdicts only, `verdict_source` `sec_filing_text` or `web`, on the statement and its other mentions; local dry build 20,228 rows, `check.py` 0 errors ([1120](../../worklog/longtimenos/1120.md), PR #188, branch `longtimenos/resolve-m4-13-label-input`) |
| M4-13.3 | SEC filing text: find the later filings that state the event; an LLM step (model, prompt, parameters fixed and logged) returns done / not done / not stated with the quoted sentence | code + tests + verdicts | **[SIDE EFFECT]** LLM calls (approved by the team, 2026-11-12) | done for the 37,036 development statements: 15,086 verdicts from the SEC step (`docs/experiments/m4-13-non-numeric-full.md`, [1119](../../worklog/longtimenos/1119.md), PR #182) |
| M4-13.4 | Web sources for claims the filings cannot reach: store URL, retrieval time, content hash and the extracted fact only; absence of evidence is `indeterminate` | code + verdicts | **[SIDE EFFECT]** web requests | done for the development statements of the nine event strata: 3,148 asked, 1,386 verdicts (`docs/experiments/m4-13-non-numeric-full.md`, [1119](../../worklog/longtimenos/1119.md), PR #182) |
| M4-13.5 | Coverage per source and event type, and a hand-checked sample recorded with its sample and checks | `docs/evidence/` file | none | cut for MS4: the hand-checked sample is deferred (longtimenos, 2026-11-24: "人工抽样先不做"), so assumptions 1 and 2 stay unchecked and no accuracy is claimed; the full run's coverage per source, stratum and event type is in `docs/evidence/m4/non_numeric_pilot/v3_full/summary.json` ([entry](../../worklog/longtimenos/1124.md) "M4-04 market data") |
| M4-13.6 | Verdicts into the new label run with M4-12 | `labels/<run_id>/` | **[SIDE EFFECT]** create-only GCS write (ADR-0017) | done: `labels_20261120_r5`, one v5 run with M4-12.6 ([entry](../../worklog/longtimenos/1120.md), PR #190). Counts per `verdict_source` are in its manifest and `counts.md`; counts per event type stay in the run's `summary.json` (the label store has no event-type column) |

## Acceptance

- Offline tests for event matching and the web rule (no evidence never gives `not_fulfilled`); skipped count stated.
- The label run reports counts per `verdict_source` and event type.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | Deal closings, spin-offs, approvals and financing are stated in a later 8-K or 10-Q | the hand-checked sample (M4-13.5) |
| 2 | Web evidence can be dated to when it became public | the stored retrieval metadata of the sample |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| Web sources (step 4) in MS4 | in MS4; MS5 | MS4, after step 3; moved to MS5 if step 3 is not done by 2026-11-23 | the SEC-filing verdicts ship either way |
| Where a web verdict's retrieval time and content hash are kept | a new label-store column (a new schema version and ADR); the committed evidence file | the committed evidence file (`docs/evidence/m4/non_numeric_pilot/v3_full/verdicts.csv.gz`, `retrieved_at` and `content_sha256`, matched by `source_run` + `proposition_id`); decided by longtimenos, 2026-11-19 | the label store stays `label_store_v5` with no new column and no new ADR; a consumer that shows them joins the evidence file |
| Does a withdrawal that names no metric reach a non-numeric claim | yes (ADR-0035 item 5 as written); no, it withdraws financial guidance only | no: decided by longtimenos on 2026-11-20 as an amendment of ADR-0035 item 5, accepted 2026-11-23 | on the dry build with the tracked withdrawals, 2 M4-13 rows are `withdrawn` instead of 80 |

## Risks and fallbacks

- The owner also has M4-11 (dynamic probability): if both run late, step 4 moves to MS5 first.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-11-12 | paranxia919 (agent session) | follow | Plan created from the team's MS4 split v8; owner longtimenos. |
| 2026-11-12 | longtimenos (owner; agent session) | modify | The web licensing clause is dropped, as AGENTS.md since PR #145 (ADR-0032 amendment); each web verdict keeps its link, retrieval time and content hash. Tasks, status, dates and dependencies unchanged. |
| 2026-11-16 | longtimenos (owner; agent session) | modify | Status `in-progress` (pilot, `docs/worklog/longtimenos/1116.md`); current state corrected (37,036 statements; the feasibility key merges statements); M4-13.1, .3, .4 and .5 `in-progress`. Open for the owner: M4-13.5's hand-checked sample is not a gate (ADR-0032 amendment, no human check in the data part); keep it as a measurement or use automated checks only. Dates and dependencies unchanged. |
| 2026-11-16 | longtimenos (owner; agent session) | modify | Method choices for M4-13.1: reader Claude Sonnet 5.5 alone (a Haiku cascade saved about a third without improving accuracy), web step for the nine event strata only; the full development run is split by company among the five teammates (`docs/resolve/m4_13_shard_runbook.md`). Tasks, dates and dependencies unchanged. |
| 2026-11-19 | longtimenos (owner; agent session) | modify | Full development run merged and scored (`docs/worklog/longtimenos/1119.md`, `docs/experiments/m4-13-non-numeric-full.md`): M4-13.3 and .4 `done` for the development statements, so step 4 stays in MS4 (the decision's default); M4-13.5 points to the full run's coverage; current state updated. Status, dates and dependencies unchanged. |
| 2026-11-19 | paranxia919 (M4-12 owner; agent session) | modify | M4-13.2 `doing`: the shared schema is ADR-0042 (`label_store_v5`, PR #181); M4-13's input to the builder is still to add. Status, dates and dependencies unchanged. |
| 2026-11-20 | longtimenos (owner; agent session) | modify | M4-13.2 `done`: the builder input `--non-numeric` (`docs/worklog/longtimenos/1120.md`); current state updated. Decision added: a web verdict's retrieval time and content hash stay in the committed evidence file, so the schema stays v5 with no new ADR. M4-13.6 stays `todo`. Status, dates and dependencies unchanged. |
| 2026-11-20 | longtimenos (owner; agent session) | modify | Decision: a withdrawal that names no metric does not reach a non-numeric claim (ADR-0035 item 5 amendment, proposed; `withdrawn.reaches`). Status, dates and dependencies unchanged. |
| 2026-11-20 | longtimenos (owner; agent session) | modify | M4-13.6 `done`: `labels_20261120_r5`, one v5 run with M4-12 (M4-12.6); current state updated. Status, dates and dependencies unchanged. |
| 2026-11-23 | longtimenos (owner; agent session) | follow | The ADR-0035 item 5 amendment (a withdrawal that names no metric does not reach a non-numeric claim) accepted by longtimenos after asking the team; the decision row says so. Status, dates and dependencies unchanged. |
| 2026-11-24 | longtimenos (owner; agent session) | modify | M4-13.5's hand-checked sample deferred by the owner (cut for MS4; coverage done); assumptions 1 and 2 stay unchecked. Plan status stays `in-progress` (M4-13.1 open); dates and dependencies unchanged. |
| 2026-11-26 | longtimenos (owner; agent session) | modify | M4-13.1 `done`: the method spec is the frozen v3 configuration and its prompts (no new work). Every task is `done` or `cut` (M4-13.5), so the plan is `done`; index and roadmap rows synced. |

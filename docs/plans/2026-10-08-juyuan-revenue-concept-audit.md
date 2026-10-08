---
title: Audit revenue-concept selection in fin_periods (r2) for silent errors like CHTR, and evaluate fix rules without changing production
owner: juyuan
agent: claude-code
stage: process
status: done
branch: juyuan/process-revenue-concept-audit (stacked on juyuan/infra-publish-unpushed-work, PR #2, because src/process is not on main yet)
created: 2026-10-08
updated: 2026-10-08
related: [docs/plans/2026-10-02-juyuan-processed-layer.md, docs/plans/2026-09-29-juyuan-raw-layer-audit.md]
---

# Audit revenue-concept selection in `proc_20261002_r2`

## Goal
Find out whether the "first revenue concept present in the accession" rule (`src/process/xbrl.py`, `REVENUE_CONCEPTS`) silently picks a wrong
(partial) concept for periods other than the CHTR FY2022-25 10-Ks that were caught only because a derived Q4 went negative.
Artifacts: a full per-period concept audit, an evidence-card set read and adjudicated by the agent from the filings' cleaned text,
a reconciliation (error rate inside the flagged set F, miss rate on a control sample), an evaluation of 2-3 candidate rules with simulation on all of r2,
a draft `config/revenue_concept_overrides.yaml` (not wired in), a selection hook in `xbrl.py` that is configurable but defaults to today's behaviour,
and a regression fixture + tests built from the high-confidence judgments. **Production rule and published run r2 are not changed.**

## Context read
- `docs/STATUS.md`: open decision 1 (CHTR partial concept, `revenue_concept_suspect`), caveat 8 (revenue concept switches at the 2018 standard for 31 companies).
- `docs/plans/2026-10-02-juyuan-processed-layer.md` (evidence for CHTR: `...IncludingAssessedTax` 0.9-1.1 B vs `Revenues` ~54 B in the same accession; proposed fix "use the larger if > 1.5x").
- `src/process/xbrl.py`: concept is chosen **per accession** (first of `REVENUE_CONCEPTS` present in that accession), then used for every period of that accession;
  existing diagnostic `revenue_alt_ratio` only compares the six priority concepts, so it cannot see other Revenue/Sales concepts.
- `src/process/upload.py`: `_targets` uploads every file under `<run>/qc/`. **Audit outputs therefore must not be written into a run's `qc/`**; they go to `ingest_outputs/qc/` (local, outside any run).
- `skills/2-data-stage.md` (no silent fixes, rule tables in versioned YAML, first-reported values, determinism), `skills/5-verify.md` (report skips honestly).
- Overlap: PR #2 (draft, same owner) is the only open branch touching `src/process`; no one else's plan covers this audit. `git fetch --all` done 2026-10-08 (origin/main has moved ahead of local main; not merged here).

## Scope and non-goals
- In scope: A1 deterministic detection on all 50 companies; A2 evidence cards for F plus a seeded control sample; A3 agent adjudication (no external model API);
  A4 reconciliation after the key is read; A5 rule evaluation, configurable selection hook, YAML draft, fixture + tests.
- Not doing: changing the production rule or any gate/expectation; publishing a new run id; any GCS read or write (inputs are the local `raw_cache` and `processed_local/proc_20261002_r2`);
  touching the universe, `raw/` or the held-out set; resolving the other open decisions (gross-margin set, level guidance, D7, YHOO).
- Stop condition from the task: if |F| > 400, stop after A1 and report the count.

## Plan
1. Branch (done: `juyuan/process-revenue-concept-audit`), this plan. Nothing is committed or pushed until the owner asks.
2. **A1** `src/process/qc_revenue_audit.py` (new, offline, deterministic) + CLI `--step a1`:
   candidate set = priority concepts + us-gaap concepts whose name contains `Revenue` or `Sales`, excluding names containing `Cost`, `Deferred`, `Remaining`, `Receivable`, `Expense`, `Percentage`
   (the exact definition is written into the report). USD, duration facts, same accession, identical start/end (companyfacts has no dimensional facts).
   One row per `fin_periods` period (non-derived; `period_status=ambiguous` skipped and counted) -> `ingest_outputs/qc/revenue_concept_audit.csv`
   (cik, accession, period, selected concept/value, max candidate concept/value, ratio). F = ratio < 0.9, plus periods whose selected revenue vs the adjacent same-type period (Q/Q, FY/FY) is outside [0.4, 2.5];
   a derived Q4 is replaced by its FY and 9M-YTD input periods. Counts by company and by year. **Stop and report if |F| > 400.**
3. **A2** cards: all of F + control sample (non-F, 2 random per company, fixed seed, written to the manifest), 25 cards per batch ->
   `ingest_outputs/qc/revenue_cards/cards_batch_NNN.jsonl`; the selected concept/value are written only to `key.jsonl` (with `is_control`) and are not read until A4.
   Text evidence: 3-5 revenue-label hits per card from the accession's cleaned text, each with 1-2 lines of context, the nearest preceding period header and the unit note, <= ~2,000 chars per card.
4. **A3** adjudication by reading each card (text only first, unit normalised to USD, then compare with candidates, tolerance 0.5%). After each batch the rows are appended to
   `ingest_outputs/qc/revenue_adjudication.csv` (resumable). No external model call.
5. **A4** read `key.jsonl`; error rate inside F per company and per "selected -> correct" pair; control-sample misses and why the ratio test missed them; low-confidence / `cannot_determine` list for the owner.
6. **A5** candidate rules (e.g. today's order, "use the largest candidate if selected < 90% of it", per-company coverage table): accuracy on high-confidence labels, simulation on all of r2 (new negative Q4s, new out-of-range adjacent ratios).
   Make the selection in `xbrl.py` configurable (default identical to today's behaviour), draft `src/process/config/revenue_concept_overrides.yaml` (not loaded by the pipeline),
   fixture `tests/process/fixtures/revenue_adjudicated.csv` and tests (rule-under-test must pick every high-confidence row correctly; expected to fail until stage 2 picks a rule).
7. Report: `ingest_outputs/qc/revenue_concept_audit_report.md` (and the Outcome below). Findings others rely on go to `docs/STATUS.md` in the PR, not only to the local report.

## Verification
- `uv run --project src/process pytest tests/process -q`: baseline before my change (68 passed on the owner's machine per STATUS) vs after; report passed/skipped/xfailed separately.
- Default-config equivalence: rebuild stage C with the configurable hook at defaults and compare `fin_periods` with r2 (`--compare-with proc_20261002_r2` on a fresh local run id that is **not** uploaded); must be byte-identical for tables. A code change makes r2's manifest code hash stale: r2 stays published as is and a new run id is needed before any upload.
- A1 self-checks: every selected value equals the fact value of the selected concept in that accession/period; row count = non-derived, non-ambiguous `fin_periods` rows; control sample reproducible from the seed.
- A3: evidence-first order respected (key.jsonl untouched until all batches are adjudicated); counts of high / medium / low / cannot_determine reported.

## Risks and open questions
- Name-based candidate set is broad (e.g. `ProceedsFromSales...`, gross-sales concepts); a "largest candidate" rule can pick a gross or non-revenue concept. A5 measures this on labels instead of assuming.
- Text evidence may not contain a usable total-revenue line for some periods (units unclear, header missing): those become `cannot_determine`, not guesses.
- Segment-reporting companies may show several revenue-like lines; the adjudicator must read the consolidated total only.
- Making the selection configurable edits `src/process/xbrl.py`; it must not change output. If equivalence fails, revert the hook and report.
- Anything that changes which revenue is used downstream (production rule) is a stage-2 decision for the owner (STATUS open decision 1).

## Progress log
- 2026-10-08  read STATUS, plans, skills, `xbrl.py`, `upload.py`, text format; branch created; plan written. Next: A1.

- 2026-10-08  A1 done: 4,950 non-derived periods audited, selected value == fact value of selected concept for all; F = 129 (< 400, continue); 2 ambiguous periods skipped. Only 52 of the 129 F rows have cleaned text (the other 77 were first reported before the 2016 window) -> they get `cannot_determine` by rule. A2 done: 229 cards in 10 batches (152 with text evidence = 52 F + 100 controls; 77 without), key in `ingest_outputs/qc/revenue_cards/key.jsonl` (unread). Next: A3 adjudication from batch 001.

- 2026-10-08  A3 done: 229 cards adjudicated (151 high confidence read from text, 78 `cannot_determine`: 77 by rule without text, 1 KHC unreadable). A4 (key read only afterwards): F adjudicated 51 -> 4 wrong (all CHTR FY2022-25 10-Ks), CELG 0.2% near-miss; controls 0/100 wrong. A5: rules simulated; `revenue_rules.py` added, `xbrl.build_company(revenue_rule=)` hook with default unchanged; YAML draft, fixture, tests written. Full rerun `proc_20261008_t2 --compare-with proc_20261002_r2` byte-identical. Docs updated. Nothing committed or pushed.
- 2026-10-08  Owner requested publication. Changes are being published separately from the production-rule decision in PR #3; the earlier note that nothing was committed described the audit's completion before this request.
- 2026-10-08  Surprise recorded: the QC gate D2 lists `pilot/` in GCS on every full rerun (metadata only, ~0.4 MB per run; 0 object bytes because all pilot files are cached). The plan had assumed no GCS access.

## Outcome
**Findings** (full report: `ingest_outputs/qc/revenue_concept_audit_report.md`, local).
* A1: 4,950 non-derived `ok` periods audited (787 derived Q4 not carded, 2 `ambiguous` skipped); the selected value equals the selected concept's fact value for all 4,950. F = 129 (ratio < 0.9: 28+; adjacent ratio outside [0.4, 2.5]; inputs of flagged derived Q4s), below the 400 stop line. 77 of the 129 were first reported before 2016, so there is no cleaned text for them.
* A3/A4: 51 flagged periods adjudicated against filing text: 4 wrong (CHTR 10-K FY2022, 2023, 2024, 2025: `...IncludingAssessedTax` ~$0.9-1.1B instead of `Revenues` ~$54-55B), 47 correct (false positives: pro forma / equity-method / gross-sales concepts as the larger candidate, INTU seasonality, 2020 revenue collapses, CHTR neighbours of the broken Q4s). Controls: 100 random non-flagged periods, 100 readable, 0 wrong (95% Wilson upper bound 3.7%; 0/52 among those with more than one candidate, upper bound 6.9%). One near-miss: CELG Q1 2018 selected net product sales 3,531M, total revenue 3,538M (0.2%). 78 flagged periods not adjudicable (listed in `revenue_manual_review.csv`).
* A5 (simulation on all of r2, labels = 151 high-confidence readings): baseline 147/151 (0.5% tolerance); R1 `Revenues` first 151/151, changes 254 periods (245 by <= 0.1%, 8 CHTR); R2 guard 0.9 over priority concepts 151/151 (150 strict), changes 8 CHTR periods; R3 CHTR override same as R2; R2b guard over the broad name set 141/151 and 15 new out-of-range adjacent ratios. Negative derived Q4: 5 -> 1 under R1-R3 (the rest is MDLZ FY2012, a recast/spin-off basis mismatch, not a concept problem). No rule adopted.

**What changed in the repo** (uncommitted): `src/process/revenue_rules.py` (new), `src/process/qc_revenue_audit.py` (new, offline QC tool), `src/process/config/revenue_concept_overrides.yaml` (draft, not read by the pipeline), `src/process/xbrl.py` (+`prepare_facts`, `revenue_rule=` hook, default `revenue_rules.PRODUCTION` = baseline), `src/process/stage_xbrl.py` (optional `revenue_rule`), `tests/process/test_revenue_rules.py`, `tests/process/test_revenue_audit.py`, `tests/process/fixtures/revenue_adjudicated.csv`, `src/process/README.md`, `docs/STATUS.md`.

**Verified** (commands run on this machine, 2026-10-08):
* `uv run --project src/process pytest tests/process -q`: **89 passed, 1 xfailed, 0 skipped** (before my change: 68 passed). The xfail is `test_production_rule_selects_every_adjudicated_period_correctly` (strict): mutation check, with `PRODUCTION` temporarily set to the R2 guard it XPASSes (strict) and fails, then restored. The 4 data-level tests in `test_revenue_rules.py` and the existing data-level tests need the local `ingest_outputs/raw_cache`/processed run and **skip without them**.
* `uv run --project src/process python -m src.process.run --stage all --run-id proc_20261008_t2 --compare-with proc_20261002_r2` (final code, local, not uploaded): 37/37 gates ok; `dim_company`, `filings`, `sentences`, `fin_periods`, `filing_context`, `rejects.csv` and 4,059 text files byte-identical to r2; 1 min 42 s. (An earlier run `..._t1` before the last code edit gave the same result and was deleted.) The published r2 is untouched and its manifest code hash is now stale relative to the working tree, so any new publish needs a new run id.
* A1 self-check (4,950 of 4,950), blind order (the key was opened only after all 229 cards were adjudicated), control sample reproducible from seed 20261008.

**Not done / not verified**
* No commit, push or PR (not requested); no ADR written (the decision is still open). `python3 scripts/check_plan.py --files <this plan> src/process/revenue_rules.py`: plan-check ok.
* The 78 flagged periods (77 pre-2016) are unverified; periods first reported before 2016 were never sampled; the F rule cannot see a total tagged only with a company-extension concept (the controls bound this at < 3.7%).
* R1+R2 combined was not evaluated. No Docker image built. No SEC access was used.
* Adjacent, not adjudicated: derived Q4 rows whose first-reported and latest values differ by > 5% (39; 14 first filed 2016+) as a lead for other Q4 basis problems.

## Handoff
* Read first: `ingest_outputs/qc/revenue_concept_audit_report.md` (local only), then `src/process/revenue_rules.py` and `tests/process/test_revenue_rules.py`.
* Next step (owner decision, STATUS open decision 1): pick R1/R2/R3 or another rule, set `revenue_rules.PRODUCTION` (candidates are in `src/process/config/revenue_concept_overrides.yaml`), remove the `xfail` marker (it will turn red as soon as the rule fixes the 4 CHTR periods), rerun with a **new run id**, check `--compare-with` only for what should differ, then `--stage upload` (a [SIDE EFFECT], create-only). Write an ADR for the choice.
* Local-only artifacts: `ingest_outputs/qc/` (A1-A5 outputs, cards, key, adjudication; the fixture in the repo carries the high-confidence part) and `ingest_outputs/processed_local/proc_20261008_t2/` (scratch rerun, 2.5 GB, can be deleted).
* Risks: the audit does not cover pre-2016 periods or a company-extension-only total; the guard rule's 0.9 threshold and priority set were validated only on r2.

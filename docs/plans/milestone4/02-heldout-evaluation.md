---
title: Held-out outcome evaluation with frozen pipeline versions
plan_id: M4-02
milestone: 4
stage: eval
status: done
owner: juyuanjuyuan
reviewers: []
internal_due: 2026-11-25
depends_on: [M4-01, M3-04, M3-01]
course_reqs: []
proposal_refs: ["team proposal MS4: test on claims issued since 2025; compare with existing models", "detailed proposal: Evaluation table, leakage-safe splits, baselines"]
created: 2026-10-08
updated: 2026-11-26
---

# M4-02 Held-out outcome evaluation with frozen pipeline versions

> Part of this milestone ([index](README.md), [roadmap](../README.md)). Synchronize headers, index and roadmap in the same PR (AGENTS.md section 9). Scope decision: [ADR-0005](../../decisions/ADR-0005-single-outcome-task.md).

## Goal

Evaluate frozen outcome predictors and baselines once on claims issued from 2025-01-01 whose outcomes are available by the declared cut-off. Separately report the automated checks of the inference-only extraction and of the resolver, so their errors are not mistaken for outcome model performance.

## Requirement trace

- Final out-of-sample evidence for ADR-0005's single learned task. No held-out labels for prompt selection, training, calibration or hyperparameters.
- Verdicts, temporal split/purge and the separate prospective set (D13, ADR-0036) remain unchanged.

## Current state (as of 2026-11-26)

- **Done 2026-11-26:** every candidate of `ms4_heldout_v1` ran once, `ok`, with the same counts (`docs/experiments/ms4-heldout.md`). A0 (2026-11-25): its values beat B3 and B4, its p is worse than the base rate B2. B2 and B2p (2026-11-26, longtimenos' machine): they beat B0 from 90 days before the release on; at t0 the interval reaches zero. Analyst benchmark (ADR-0041 item 4): at 30 days neither beats the consensus-only model; at t0 and 90 days both do. MS4 held-out reads: the M4-02.8 LLM rerun's input and the three attempts (all logged). M4-01 re-froze on `labels_20261123_r2` (A0 kept; A0 and B2p published, PR #218); M3-01 provides labels and split.
- The protocol is frozen (M4-02.1, 2026-11-24, PR #227: code `bba1dea`, candidates `a0`, `b2`, `analyst`); the guarded entry point `src/eval/heldout.py` (M4-02.3, PR #170) ran each candidate once and refuses a commit whose `src/eval`, `src/predict` or `src/resolve/split.py` differ from `bba1dea`. Since the last run, `tests/eval` checks the three run records against the protocol instead of holding those paths, so they may change again (PR #235). The scorer of the frozen group A candidate with B1-B4 and the early LLM score (`quantile_model`, M4-02.6/.7/.8) and a `preflight` rehearsal exist (PR #178); `src/eval` must not change after the frozen code commit, so they are on `main` before the freeze. The B2 and B2p (M4-11) scorer `dynamic_model` and the ADR-0041 `analyst_benchmark` exist (PR #221) and run on longtimenos' machine (licensed data); the group A scorer follows A0's withdrawn handling (PR #220).
- Sample size is expected to be small; eligibility and support must be counted, not assumed.
- D25 decided (ADR-0020, 2026-10-29): the held-out test also holds the claims of the 300 added companies (same split and purge). Results are reported in three columns: the 50; the 300 weighted by `inclusion_prob`; the 350 unweighted for reference. The ADR-0015 numbers stay labelled as the 50-company run.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M4-02.1 | Protocol before access: predictor/baseline hashes, extraction model/prompt/example/schema hashes, label-store and processed versions, numeric targets/units, metrics and breakdowns, intervals, cut-off, unresolved rules, D13 and any predeclared trading variants | `docs/experiments/ms4-heldout-protocol.md` | none | done 2026-11-24: `ms4_heldout_v1` frozen (code `bba1dea`, `labels_20261123_r2` with its sha256, cut-off 2026-10-29, `withdrawn_in_value_metrics: true`, candidates `a0`, `b2`, `analyst` with every artifact's sha256); `heldout check` ready; A0's preflight passes on the frozen file (`docs/evidence/ms4/heldout_freeze/`). Merged to `main` before any candidate's run ([`docs/worklog/juyuanjuyuan/1118.md`](../../worklog/juyuanjuyuan/1118.md), [`docs/worklog/juyuanjuyuan/1124.md`](../../worklog/juyuanjuyuan/1124.md), PR #170, PR #220, PR #227) |
| M4-02.2 | Freeze held-out manifest by issue date and outcome availability. Open/live claims stay out of scored outcomes; outcomes arriving later belong only to the separate prospective set | set manifest | none | done 2026-11-24: closed on the frozen definition, no separate file and no extra read (the default; a separate file needs a `manifest` candidate added to the frozen protocol and one more read). The scored set is fixed by the frozen label file's sha256, the cut-off 2026-10-29 and `partition()` at `bba1dea`; A0's run lists its 562 claims with identity and dates (`docs/evidence/ms4/heldout/a0/claims.parquet`, `excluded.parquet`) and records the counts per group (981 scored, 72 indeterminate, 0 after the cut-off, 28,643 out of scope), which every later attempt must repeat. The prospective set (ADR-0036) is not in this label run's held-out split: its outcomes come with later label runs (M5-04.7). The `manifest` scorer stays unused ([`docs/worklog/juyuanjuyuan/1124.md`](../../worklog/juyuanjuyuan/1124.md), PR #230) |
| M4-02.3 | One evaluation entry point with final_evaluation flag, access log and refusal of an unapproved repeated run for the same candidate. No configuration selection after access | `src/eval/heldout.py` + offline tests | run-record writes only under approved prefix | done 2026-11-24: A0's attempt 1 ran through every guard at `217d52e` (frozen paths equal to `bba1dea`): ledger `gs://claimledger/runs/heldout/ms4_heldout_v1/a0/attempt_1.{start,result}.json`, access log 3 -> 4 lines, `run.json` byte-identical to the ledger record ([`docs/worklog/juyuanjuyuan/1124.md`](../../worklog/juyuanjuyuan/1124.md), PR #230). Built 2026-11-18 with 22 offline tests ([`docs/worklog/juyuanjuyuan/1118.md`](../../worklog/juyuanjuyuan/1118.md), PR #170) |
| M4-02.4 | Automated checks of the fixed LLM preprocessing on the held-out documents: schema validity, quote grounding and verifier-call counts. No human annotation (team decision 2026-11-12: no human checks in the data part), so no number is called accuracy. Nothing here becomes a few-shot example or triggers retuning | preprocessing check table | none | done 2026-11-20: `src/eval/preprocessing.py`; run on the three extraction runs (`docs/evidence/ms4/preprocessing/`): held-out period 29,822 records in 2,910 filings, schema 29,822, run provenance 29,822, quote grounded in the processed sentences 29,821 (1 table-row quote whose offsets undercount the cell separators), verifier outcome kept 26,287 / fixed 712 / added 2,821; call counts from the run logs of all 11 shards, which cover every filing with records: 3,309 held-out-period filings run, 3,938 chunks, 3,982 extraction and 3,944 verifier call attempts, 0 failed filings, 196 rejected propositions. If the label run frozen by D-1 rests on other extraction records, rerun the command ([`docs/worklog/juyuanjuyuan/1119.md`](../../worklog/juyuanjuyuan/1119.md), [`docs/worklog/juyuanjuyuan/1120.md`](../../worklog/juyuanjuyuan/1120.md), PR #179); 2026-11-24: rerun on the frozen label run's inputs (all five extraction runs, `proc_20261122_r1` sentences, run logs of all 13 shards; `docs/evidence/ms4/preprocessing_labels_r2/`): held-out period 30,775 records in 3,036 filings, schema and provenance 30,775, grounded 30,774, verifier kept 27,069 / fixed 735 / added 2,969; 3,440 filings run, 4,124 extraction and 4,086 verifier call attempts, 0 failed ([`docs/worklog/juyuanjuyuan/1124.md`](../../worklog/juyuanjuyuan/1124.md), PR #230) |
| M4-02.5 | Cut 2026-11-12 (team decision: no human checks in the data part). The resolver is reported by its automated checks instead (offline rule tests, byte-identical reruns, verdict counts by tier, reason and `verdict_source`), in M4-02.9 | none | none | cut |
| M4-02.6 | Predict realized outcomes: point MAE/RMSE, quantile pinball loss; compare trained predictors and eligible ordinary LLM/numeric baselines on the same set. Probability Brier/Murphy, reliability and ECE where emitted; sample sizes/intervals by family/year | outcome tables + figures | none | done 2026-11-26: A0 with B1-B4 (attempt 1, 2026-11-25, `docs/experiments/ms4-heldout.md` sections 3-5): MAE minus B3 -0.34 [-0.58, -0.14], minus B4 -0.42 [-0.89, -0.09]; Brier 0.132 against B2's 0.113, difference +0.019 [-0.000, +0.037] (product-rule check fails, as on development). `b2` and `analyst` (attempt 1 each, 2026-11-26, longtimenos' machine, PR #234; sections 7-8): B2 minus B0 at 30 days -0.053 [-0.072, -0.037], B2p -0.048 [-0.068, -0.029], at t0 -0.013 [-0.025, +0.000] and -0.010 [-0.022, +0.004]; ADR-0041 headline at 30 days (240 claims): B2 minus consensus-only -0.005 [-0.015, +0.007], B2p +0.015 [-0.007, +0.043], neither beats it ([`docs/worklog/juyuanjuyuan/1124.md`](../../worklog/juyuanjuyuan/1124.md), [`docs/worklog/longtimenos/1126.md`](../../worklog/longtimenos/1126.md), [`docs/worklog/juyuanjuyuan/1126.md`](../../worklog/juyuanjuyuan/1126.md), PRs #230, #234, #235). Scorers: PRs #178, #220, #221 |
| M4-02.7 | Empirical interval coverage/width and insufficient-support share; report temporal shift and small-n limits | uncertainty table | none | done 2026-11-24 (A0; B2 and B2p emit no interval): 80% coverage 0.782 [0.725, 0.840], width 8.92; 2025 0.774, 2026 0.813; the 50 0.734; insufficient support 0 of 561; no cell under 30 claims (`docs/experiments/ms4-heldout.md` sections 3-4, [`docs/worklog/juyuanjuyuan/1124.md`](../../worklog/juyuanjuyuan/1124.md), PR #230) |
| M4-02.8 | Outcome LLM baseline uses structured claims and t0 history only, a frozen prompt/model and optionally earlier development few-shot pairs whose outcomes were known before each evaluated t0. The LLM baseline is gpt-oss-120b (ADR-0013; gpt-oss-20b withdrawn, ADR-0015); it was scored on the held-out test early (M2-09.8, ADR-0015), so this task reuses that result, compares on the common claim set and reruns the frozen setup on the claims the early run did not score, which includes the held-out claims of the 300 added companies (ADR-0020; a held-out use with Vertex spend, cap set in this task); score only claims whose outcome became public after the model's documented pretraining cutoff (release date when none is published), with the ADR-0013 disclosure (no knowledge probe); show full-set numeric results and separate common eligible-set comparisons. No outcome labels in provider requests | release dates, eligible-set manifest, predictions | **[SIDE EFFECT]** uncached API calls require D5 | done 2026-11-24: the 557 responses (early run plus the rerun of 2026-11-24, `docs/evidence/ms4/llm_rerun/`, PR #227) scored inside A0's attempt: 552 claims with a valid answer, all in A0's set, so common and full set coincide. A0 minus LLM: MAE -1.64 [-2.79, -0.88], Brier -0.061 [-0.090, -0.031]; LLM minus B3 MAE +1.29 [+0.55, +2.44], minus B2 Brier +0.082 [+0.050, +0.113]; ADR-0013 disclosure (`docs/experiments/ms4-heldout.md` section 6, [`docs/worklog/juyuanjuyuan/1124.md`](../../worklog/juyuanjuyuan/1124.md), PR #230) |
| M4-02.9 | Report all candidates tried, unsupported metrics/cells, exact commands and provenance. Report extraction quality as separate preprocessing evidence | `docs/experiments/ms4-heldout.md` | none | done 2026-11-26: `docs/experiments/ms4-heldout.md` reports every candidate and attempt (`a0`, `b2`, `analyst`, each attempt 1 of 1, `ok`), counts first, metrics with intervals, the disclosures (ADR-0013, ADR-0041, the earlier held-out reads of section 2), exact commands and provenance; `docs/evidence/ms4/heldout/tables.py` prints every table from the run records. Unsupported cell: group B's column of the 300 weighted by `inclusion_prob` (the frozen scorer breaks down unweighted; not computed afterwards, which would read held-out outcomes again). Preprocessing evidence rerun on the frozen label run's five extraction runs ([`docs/worklog/juyuanjuyuan/1124.md`](../../worklog/juyuanjuyuan/1124.md), [`docs/worklog/juyuanjuyuan/1126.md`](../../worklog/juyuanjuyuan/1126.md), PRs #230, #235) |

## Acceptance

- Protocol/configuration commits precede access. Report one frozen candidate evaluation with actual n and reason counts.
- Numerical labels trace to first-reported XBRL; predictions never use later facts.
- Baselines use the same reported subset; LLM eligibility exclusions (ADR-0013) are explicit and every LLM score carries the ADR-0013 disclosure.
- No audit/prompt retuning on held-out. Every interval/probability claim is supported by its corresponding metric.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | Enough scored held-out rows exist | labels by family/date/status |
| 2 | No earlier script accessed held-out labels | access logs and loader checks |
| 3 | LLM baselines' documented pretraining cutoff (or release date) and eligible outcomes are known | provider model card and manifest (no knowledge probe, ADR-0013) |
| 4 | All layers use one data cut-off | frozen protocol and version records |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| D13 | prospective separate; merge into held-out | decided 2026-11-12 (team): separate, ADR-0036 | avoids changing final-test meaning |
| Sparse cells | show counts only; pool declared groups | counts/support first | no unsupported performance claims |
| D27 analysts' consensus as the benchmark (ADR-0041, accepted 2026-11-23: the default) | keep the required baselines only; the consensus as a research benchmark | benchmark; I/B/E/S and CRSP features may feed the served model, which shows only its probability | the held-out report adds the consensus comparison, disclosing that this model family's held-out set was read before (research branch, 2026-11-06) |

## Risks and fallbacks

- No eligible post-release LLM outcomes: show n=0 and no LLM score; never waive the contamination rule.
- Poor extraction or resolver check results: report the pipeline limitation alongside model results; any fix requires a new version and approved evaluation protocol.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-17 | ewu18 (M2-09 owner; team discussion) | modify | M4-02.8, assumption 3 and acceptance follow ADR-0013 (proposed): LLM eligibility by documented pretraining cutoff, gpt-oss-120b and gpt-oss-20b predeclared, knowledge probe before access. |
| 2026-10-18 | ewu18 (M2-09 owner; team decision) | modify | Knowledge probe cancelled (ADR-0013 option 4 rejected): M4-02.8 and assumption 3 no longer wait for M2-09.7; the disclosure says no probe was run. |
| 2026-10-19 | ewu18 (M2-09 owner; team decision) | modify | M4-02.8 reuses the early held-out score of gpt-oss-120b (ADR-0015, M2-09.8). |
| 2026-10-19 | ewu18 (M2-09 owner) | modify | M4-02.8: gpt-oss-120b is the only LLM baseline (gpt-oss-20b withdrawn, ADR-0015). |
| 2026-10-29 | juyuanjuyuan (team decision; agent session) | modify | D25 decided (ADR-0020): current state adds the held-out claims of the 300 and the three reporting columns; M4-02.8 scores the frozen gpt-oss-120b setup on the added companies' held-out claims, with a cap set here. |
| 2026-11-12 | paranxia919 (agent session) | follow | Owner set to paranxia919 by the team's MS4 split of 2026-11-12 (was TBD). |
| 2026-11-12 | paranxia919 (agent session) | follow | Owner set to juyuanjuyuan (was paranxia919) by the team's MS4 split v8. |
| 2026-11-12 | longtimenos (team decisions; agent session) | modify | No human checks in the data part (team decision): M4-02.4 automated checks only, M4-02.5 cut, Goal and a risk reworded. D13 decided (ADR-0036). Owner, dates and dependencies unchanged. |
| 2026-11-17 | longtimenos (agent session) | modify | D27 (ADR-0041, proposed) added to Decisions for the auditor. Tasks, dates and owner unchanged. |
| 2026-11-18 | longtimenos (agent session) | modify | D27 revised (ADR-0041, still proposed): licensed features may feed the served model, which shows only its probability; the prospective-set headline is against B1, with B0 also reported. Tasks, dates and owner unchanged. |
| 2026-11-18 | juyuanjuyuan (owner; agent session) | modify | Status `in-progress`: M4-02.1 drafted (protocol `proposed`, freeze fields empty) and M4-02.3 built without scorers (PR #170); M4-02.2's scorer built. Current state updated. Owner, dates and dependencies unchanged. |
| 2026-11-19 | juyuanjuyuan (owner; agent session) | modify | M4-02.6/.7/.8 `in-progress`: the `quantile_model` scorer and the metrics built before the freeze (PR #178); the LLM rerun of M4-02.8 waits for the owner's go. Current state updated. Owner, dates and dependencies unchanged. |
| 2026-11-19 | juyuanjuyuan (owner; agent session) | modify | M4-02.4 `in-progress`: the automated preprocessing checks built and run on the local records (PR #179); verifier-call counts of the shards run elsewhere wait for a bucket read. |
| 2026-11-20 | juyuanjuyuan (owner; agent session) | modify | M4-02.6 row: the scorer rehearsed on A0's real artifacts (no held-out read; PR #178). Status, owner, dates and dependencies unchanged. |
| 2026-11-23 | longtimenos (agent session) | follow | D27 decided: ADR-0041 accepted by longtimenos after asking the team; the decision row says so. Tasks, dates and owner unchanged. |
| 2026-11-20 | juyuanjuyuan (owner; agent session) | modify | M4-02.4 `done`: call counts from every shard's run logs (bucket read), which cover every filing with records (PR #179). Plan status, owner, dates and dependencies unchanged. |
| 2026-11-24 | longtimenos (agent session; juyuanjuyuan's request) | follow | M4-02.6: the B2 and analyst-benchmark scorers are built (`src/eval/dynamic_scorers.py`, PR #221), before the freeze commit; they run on longtimenos' machine (licensed data). Plan status, owner, dates and dependencies unchanged. |
| 2026-11-24 | juyuanjuyuan (owner; agent session) | modify | M4-02.1 and .6 rows and current state: D-1 and D-2 filled in the protocol draft; the group A scorer follows the training run's withdrawn handling (PR #220); B2, B2p and the analyst benchmark are #221's scorers. Status, owner, dates and dependencies unchanged. |
| 2026-11-24 | juyuanjuyuan (owner; agent session) | modify | M4-02.1 `done` (protocol frozen, PR #227); M4-02.8: the LLM rerun done before the freeze; current state. Plan status, owner, dates and dependencies unchanged. |
| 2026-11-24 | juyuanjuyuan (owner; agent session) | modify | A0's held-out attempt ran: M4-02.2, .3, .7, .8 `done`; .6 and .9 in progress until `b2` and `analyst` run; M4-02.4 rerun on the frozen label run's inputs; current state. Plan status, owner, dates and dependencies unchanged. |
| 2026-11-26 | juyuanjuyuan (owner; agent session) | modify | `b2` and `analyst` ran (longtimenos, PR #234): M4-02.6 and .9 `done`, plan `done` (every task `done` or `cut`); current state; the repository test that held the frozen paths replaced by a check of the run records (PR #235). One deviation reported, not fixed: group B's breakdown has no column of the 300 weighted by `inclusion_prob`. Owner, dates and dependencies unchanged. |

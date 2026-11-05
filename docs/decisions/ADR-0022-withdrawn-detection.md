# ADR-0022: When a claim is `withdrawn` (resolver v1, M3-01.5)

- Status: proposed. The method (option 2) was decided by the team on 2026-11-04; the choices marked **[team]** still need the team's
  decision in the PR that adds this file; the predict owner, longtimenos, and the API owner, juyuanjuyuan, consume the new columns.
- Date: 2026-11-04
- Raised by: ewu18 (M3-01 owner), work log `docs/worklog/ewu18/1104.md`, for task M3-01.5; group chat of 2026-11-04 (withdrawn detection is
  one of the steps before training)
- Decided by: method: the team, 2026-11-04 (group chat, relayed by ewu18: the LLM reads the phrase-list candidates first); the rest pending

## Context
- `withdrawn` is one of the four verdicts (AGENTS.md section 5), but nothing assigns it. Resolver v0 scores a withdrawn claim against the
  outcome like any other and writes `withdrawal_checked = false` on every row (ADR-0012). The extractor has no withdrawal class: the schema
  and prompts of `ext_doc_v1` / `ext_doc_v1_d25` never mention it. A withdrawal must therefore be found in the filing text after the claim.
- Without it, a company that withdrew its guidance and then missed it gets `not_fulfilled`. That is a wrong label for the predictor (ADR-0005)
  and a wrong entry in the track record, where a miss must not read as bad faith (AGENTS.md section 5).
- What the text looks like (read-only probe, `docs/worklog/ewu18/1104.md` 10:58): in the committed sample (5 companies of `proc_20261002_r2`,
  149,254 sentences) a regex for withdraw/suspend/rescind/"no longer"/"not providing" near guidance/outlook/forecast matched 6 sentences.
  All 6 are "we are not providing guidance for <period>" (Meta, 2020-2025); none withdraws guidance the company had issued. Matching on
  keywords alone would mostly catch companies declining to guide, which creates no claim and withdraws nothing.
- Withdrawals are expected to cluster in March-May 2020 (COVID-19) and among the 300 companies added by ADR-0020; this is not yet measured.
- Coverage limit: `raw/` holds 10-K, 10-Q, 8-Ks with Item 2.02, and 8-Ks without it whose title marks an earnings release or a guidance
  update (ADR-0018). A withdrawal announced in an 8-K under Item 7.01 or 8.01 whose title does not match is not in the data.

## Options
1. **Lexicon over processed sentences, every candidate checked by a person** (the plan's M3-01.5): a versioned phrase list finds candidate
   sentences; a teammate who did not write the list marks each candidate as a withdrawal or not; only confirmed events reach the resolver.
   Cheap, reproducible, no new data source. Recall is limited by the phrase list and the coverage limit above.
2. **Lexicon to find candidates, an LLM to classify them, people check a blind sample**: the LLM reads each candidate with its context, so
   it handles wording and context the phrase list cannot; a new inference step with its own model, prompt, version and cost, and its errors
   are measured only by the human check. Small (one call per candidate). Chosen by the team on 2026-11-04.
2b. **An LLM reads every filing for withdrawals** (no phrase list): best recall, but it repeats the size of the extraction run (days of calls
   on the team's accounts) and cannot finish before the 2026-11-09 freeze. Not taken for MS3.
3. **Do not detect withdrawals in MS3**: keep `withdrawn` unused and document it. Keeps wrong `not_fulfilled` labels for withdrawn claims
   in the training set and the track record.
4. **Treat lowered or replaced guidance as a withdrawal**: rejected. An update ("now expects") is a new claim in the lineage (M3-01.2),
   resolved on its own t0; the earlier claim keeps its own verdict.

## Decision
Option 2 (team decision, 2026-11-04), applied as follows (rule version `resolve_v1`; code `src/resolve/withdrawn.py`):
- candidates: phrase list `src/resolve/config/withdrawal_lexicon_v2.yaml` (`src/resolve/withdrawal_scan.py`; v1 kept, see
  `docs/experiments/ms3-withdrawal-candidates.md`); on `proc_20261030_r2`: 312 candidates in 99 companies, 210 of them in 2020;
- classification: `src/resolve/withdrawal_classify.py`, run `withdrawal_cls_v1`, the frozen extraction model `claude-sonnet-5-5` (effort
  medium) through the extract runner, prompt `src/resolve/prompts/withdrawal_classify_v1.md` (the definition in item 1), each candidate with
  two sentences of context; an answer counts only if its evidence quote occurs in that text; model, prompt and config sha256 on every answer;
- the human check of item 7 decides which LLM answers the resolver uses.

**1. What a withdrawal is.** An explicit statement by the company that guidance it had issued no longer stands: it withdraws, suspends,
rescinds or no longer reaffirms its (previously issued / full-year / quarterly) guidance or outlook. These are **not** withdrawals:
- "we are not providing guidance for <period>" with no reference to guidance already issued (no claim exists to withdraw);
- revised or updated numbers ("now expects", "lowers its outlook"): a new claim (option 4);
- a warning that results will fall short of guidance: a negative update, scored by the outcome;
- conditional or risk-factor language ("we may withdraw our guidance");
- guidance for a metric the statement names that is not the claim's metric (an "EPS guidance withdrawn" sentence does not withdraw revenue
  guidance) **[team]**: default as stated; a statement with no metric applies to all of the company's guidance.

**2. Where it is read.** Sentences of the same processed run the labels are built from (`proc_20261030_r2` or later), forms 8-K, 8-K-earnings,
8-K-guidance, 10-Q and 10-K, same CIK, with the filing's t0 (EDGAR acceptance time, ADR-0019) as the withdrawal date `t0_w`.

**3. Which claims it applies to.** Event W (cik, `t0_w`, period scope, metric scope) withdraws claim C if all hold:
- same CIK, and C's metric is in W's metric scope;
- `t0_c < t0_w`: guidance issued after the withdrawal (reinstated guidance) is a new claim and is not withdrawn by it;
- `t0_w < resolved_at_c`, or C is still open: the realized number was not yet public. A withdrawal after the quarter ended but before results
  ("we withdraw our first-quarter guidance" in April) still counts;
- period scope: if W names a period ("full-year 2020", "second quarter"), C's target period must be that period; if W names none ("our
  previously issued guidance"), every claim of the company that is open at `t0_w` is withdrawn.

**4. Precedence.** `withdrawn` replaces `fulfilled`, `not_fulfilled` and `not_yet_reported`. The resolver still computes the realized value
and keeps it on the row, plus the verdict the claim would have had (`verdict_without_withdrawal`), so every analysis can use either. Claims
that are `indeterminate` for a scope reason (not forward-looking, non-GAAP, tier below 3, ...) stay as they are; `withdrawal_checked` is true
on every row of `resolve_v1`.

**5. Label store columns** (added to the v0 columns, none removed; the schema ADR of M3-01.7 freezes them): `withdrawal_checked`,
`verdict_without_withdrawal`, `withdrawn_at` (`t0_w`), `withdrawal_accession`, `withdrawal_sent_id`, `withdrawal_scope` (`period` | `all_open`),
`withdrawal_lexicon_sha256`.

**6. Use downstream** **[team]**:
- Predictor (M3-04): withdrawn claims are left out of fitting and of the evaluation set, with their count reported (as M3-04.2 says);
  whether their realized values may serve as extra numeric rows is a D8 question for the whole team.
- Track record and API: `withdrawn` is shown as its own category, never counted as a miss; open claims that are withdrawn get no prediction.
- Splits: a withdrawal is a label, not a feature; it may use information after `t0_c`. No feature may use a withdrawal after `t0_c`.

**7. Independent check.** A teammate who did not write the phrase list or the prompt (not ewu18) fills the whole blind checking sheet
`docs/evidence/ms3/withdrawal_candidates_v2_sheet.csv` (all 312 candidates) without seeing the LLM's answers or their counts. (The first plan,
every LLM `yes`/`unsure` plus 50 of its `no`, would have covered 303 of the 312 after the run, and handing over only that subset would have
hinted at the LLM's answers; the whole sheet is the same work and stays blind.) The LLM's answers are compared with the checker's in
`docs/evidence/ms3/withdrawal_check.md`: agreement on `yes` and on `no`, each with a Wilson interval. Only withdrawals the checker confirms reach the resolver; an LLM `no` that the sample shows to be unreliable is reported as a
limit, not silently corrected. The phrase list's own recall (withdrawals it never flagged) is not measured in MS3 and is stated as a limit.

## Consequences
- Stages and contracts: `src/resolve` adds `withdrawn.py`, a lexicon YAML and tests; the resolver output gains the columns of item 5 (added
  only; existing columns unchanged). Consumers: `src/predict` (longtimenos) and `src/api` (juyuanjuyuan, ADR-0021 in PR #94) must accept the new verdict
  values and columns; both owners are tagged in the PR.
- Work split: phrase list, scan, prompt and LLM run, this rule, the resolver change, tests and the label store (ewu18); the blind check
  (another teammate, to be named in this PR). Cost of the LLM run: one call per candidate on ewu18's Claude school account.
- The first label store of the 350 (M3-01.7) can be published with `resolve_v0` before this lands, so M3-04 can start; `resolve_v1` is then
  published as a new version under `labels/`, never over the old one.
- Known limits, to be stated wherever results are shown: the coverage limit in Context; phrase-list recall; claims whose withdrawal was
  announced only on a call or in a press release outside `raw/` keep their outcome verdict.
- Updates with the implementation PR: `src/resolve/README.md`, ADR-0012 (one dated line pointing here), the M3-01 plan row M3-01.5, STATUS.

## Rollback plan
The rule is code plus a versioned phrase list. `resolve_v0` output stays published; dropping this rule means publishing the next label store
without it (a new version) and reverting the resolver change. A changed phrase list is a new lexicon hash and a new label-store version.

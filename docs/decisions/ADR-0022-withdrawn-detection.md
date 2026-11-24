# ADR-0022: When a claim is `withdrawn` (resolver v2, M3-01.5)

- Status: accepted 2026-11-12
- Date: 2026-11-04 (draft); 2026-11-12 (accepted)
- Raised by: ewu18 (M3-01 owner), for task M3-01.5; group chat of 2026-11-04 (withdrawn detection is one of the steps before training).
  The draft was PR #98 (closed unmerged on 2026-11-12); its scan was PR #99, merged into the draft's branch
  `ewu18/resolve-m3-01-withdrawn-adr` only. Work log of the draft: `docs/worklog/ewu18/1104.md` on that branch.
- Decided by:
  - the method (option 2): the team, 2026-11-04 (group chat, relayed by ewu18);
  - item 1, a statement that names no metric: the team, 2026-11-12, ADR-0035 item 5 (relayed by longtimenos);
  - item 6, use downstream: the team, ADR-0035 (2026-11-12);
  - item 7, no human check: the team, 2026-11-12 (no human checks in the data part).
- First label run: `labels_20261112_r2` (`docs/evidence/ms3/labels_20261112_r2/`), classifier run `withdrawal_cls_v1`
  (`docs/evidence/ms3/withdrawal_cls_v1/`).
- Related: ADR-0012 (rule v0), ADR-0033 (rule v1, gross margin), ADR-0034 (label store v2), ADR-0035 (a withdrawn claim counts as not
  fulfilled), ADR-0032 (`verdict_source`), ADR-0006 (claim lineage).

## Context
- `withdrawn` is one of the four verdicts (AGENTS.md section 5), but nothing assigned it before this ADR. Rules v0 and v1 score a withdrawn
  claim against the outcome like any other and write `withdrawal_checked = false` on every row. The extractor has no withdrawal class: the
  schema and prompts of `ext_doc_v1` / `ext_doc_v1_d25` never mention it. A withdrawal must therefore be found in the filing text after
  the claim.
- Without it, a company that withdrew its guidance and then missed it gets `not_fulfilled` with the realized number as its evidence, and
  one that withdrew and then happened to meet it gets `fulfilled`.
- What the text looks like (read-only probe on the committed sample, 2026-11-04): a regex for withdraw/suspend/rescind/"no longer"/"not
  providing" near guidance/outlook/forecast matched 6 of 149,254 sentences, all "we are not providing guidance for <period>" (Meta,
  2020-2025); none withdraws issued guidance. Matching on keywords alone would mostly catch companies declining to guide, which creates
  no claim and withdraws nothing.
- The phrase-list scan on `proc_20261030_r2` (298 companies; `docs/experiments/ms3-withdrawal-candidates.md`) found 312 candidate
  sentences in 99 companies, 210 of them in 2020. In a word count over them (no row judged), 181 of the 201 that pair a withdrawal verb
  with guidance or outlook name no metric.
- Coverage limit: `raw/` holds 10-K, 10-Q, 8-Ks with Item 2.02, and 8-Ks without it whose title marks an earnings release or a guidance
  update (ADR-0018). A withdrawal announced in an 8-K under Item 7.01 or 8.01 whose title does not match is not in the data.

## Options
1. **Phrase list over processed sentences, every candidate checked by a person**: cheap and reproducible; recall limited by the phrase
   list and the coverage limit.
2. **Phrase list to find candidates, an LLM to classify them**: the LLM reads each candidate with its context, so it handles wording and
   context the phrase list cannot; a new inference step with its own model, prompt and version. One call per candidate. **Chosen.**
3. **An LLM reads every filing for withdrawals** (no phrase list): best recall, but the size of the extraction run. Not taken.
4. **Do not detect withdrawals**: keeps outcome verdicts on withdrawn claims. Not taken.
5. **Treat lowered or replaced guidance as a withdrawal**: rejected. An update ("now expects") is a new claim in the lineage (M3-01.2),
   resolved on its own t0; the earlier claim keeps its own verdict.

## Decision
Option 2, as rule version **`resolve_v2`** = `resolve_v1` (ADR-0033) plus withdrawals. (The draft named it `resolve_v1`; that name was
taken by the gross-margin rule first.)
- **Candidates:** `src/resolve/withdrawal_scan.py` with the phrase list `src/resolve/config/withdrawal_lexicon_v2.yaml` (v1 kept for the
  record), over the processed run the labels are built from.
- **Classification:** `src/resolve/withdrawal_classify.py`, run id `withdrawal_cls_v1` (`src/resolve/config/withdrawal_classify_v1.yaml`):
  the frozen extraction model `claude-sonnet-5-5` (effort medium) through `claude -p`, as the extraction runs; prompt
  `src/resolve/prompts/withdrawal_classify_v1.md` (the definition in item 1); each candidate with two sentences of the same document before
  and after it, the filing date, the period the filing reports and the fiscal year end month. The answer gives `is_withdrawal`
  (`yes` / `no` / `unsure`), the metric scope, the period scope and an evidence quote. An answer is used only if it fits the output
  schema and its quote occurs in the text it was given; an ungrounded `yes` is retried (3 attempts) and then not used. Model, effort and
  the sha256 of the config, prompt and output schema are on every answer.
- **Application:** `src/resolve/withdrawn.py`, items 2-4 below; only grounded `yes` answers become withdrawal events.

**1. What a withdrawal is.** An explicit statement by the company that guidance it had issued no longer stands: it withdraws, suspends,
rescinds, retracts or no longer reaffirms its (previously issued / full-year / quarterly) guidance or outlook, or says it should no longer
be relied on. These are **not** withdrawals:
- "we are not providing guidance for <period>" with no reference to guidance already issued (no claim exists to withdraw);
- revised or updated numbers ("now expects", "lowers its outlook"): a new claim (option 5);
- a warning that results will fall short of guidance: a negative update, scored by the outcome;
- conditional or risk-factor language ("we may withdraw our guidance");
- another sense of the verb (discontinued operations, withdrawn registration statements) or someone else's guidance.

**Metric scope.** A statement that names a metric withdraws only that metric's guidance ("EPS guidance withdrawn" does not withdraw revenue
guidance). **A statement that names no metric ("our previously issued guidance", "our financial outlook") applies to all of the company's
guidance** (the team, ADR-0035 item 5). Proposed amendment of 2026-11-20 (ADR-0035 item 5): such a statement does not reach a
non-numeric event claim of M4-13.

**2. Where it is read.** Sentences of the same processed run the labels are built from (`proc_20261104_r1` for the first run), forms 8-K,
8-K-earnings, 8-K-guidance, 10-Q and 10-K, same CIK, with the filing's t0 (EDGAR acceptance date, ADR-0019) as the withdrawal date
`withdrawn_at`.

**3. Which claims it applies to.** Event W withdraws claim C if all hold:
- same CIK, and C's `metric_family` is in W's metric scope (`all` for a statement that names no metric);
- C was scored (`fulfilled`, `not_fulfilled`) or is open (`indeterminate`, `not_yet_reported`); claims `indeterminate` for any other
  reason (not forward-looking, non-GAAP, tier below 3, fact missing, ...) stay as they are;
- `t0_C < withdrawn_at` (dates): guidance issued with or after the withdrawal (reinstated guidance) is a new claim;
- C is open, or `withdrawn_at < resolved_at_C`: the realized number was not public yet. A withdrawal after the quarter ended but before
  results ("we withdraw our first-quarter guidance" in April) still counts;
- period scope: if W names periods ("full-year 2020", "second quarter"), C's `target_label` must be one of them, in the company's fiscal
  calendar (`FY2020`, `FY2020Q2`, as the extractor names them); if W names none, every claim of the company that is open at
  `withdrawn_at` and in its metric scope is withdrawn.

When several events reach one claim, the earliest (`withdrawn_at`, accession, sentence) is used.

**4. Precedence and dates.** `withdrawn` replaces `fulfilled`, `not_fulfilled` and `not_yet_reported`. The row keeps the realized value
and the resolver's evidence columns; the verdict it would have had is in `verdict_without_withdrawal` and that verdict's outcome date in
`resolved_at_without_withdrawal`. Its `resolved_at` becomes `withdrawn_at`, the date the verdict became public, so the shared split
(`split.py`) places a withdrawn claim by the date of its withdrawal. Its `reason` is null and its `verdict_source` is `sec_filing_text`
(ADR-0032). `withdrawal_checked` is true on every row of `resolve_v2`.

**5. Label store columns:** schema `label_store_v3` = `label_store_v2` (ADR-0034) plus, in this order, `verdict_without_withdrawal`,
`resolved_at_without_withdrawal`, `withdrawn_at`, `withdrawal_accession`, `withdrawal_sent_id`, `withdrawal_scope` (`all_open` | `periods`),
`withdrawal_quote`; null on rows that are not withdrawn. Built by `label_store.py build --schema label_store_v3 --withdrawals <answers.jsonl>`;
the manifest records the answers' sha256, the classifier's run id, model and hashes, and counts of events and of withdrawn rows outside the
held-out split (held-out withdrawn rows are not counted: a verdict count, AGENTS.md 6.6). Gates: every changed verdict is `withdrawn`, every
other row equals rule v1's, and every withdrawn row satisfies item 3.

**6. Use downstream:** ADR-0035. A withdrawn claim counts as `not_fulfilled` in every rate and binary label (track records, base rates,
predictor labels and evaluation, the selection analysis); the label store keeps `withdrawn` and its evidence; reports give the number of
withdrawn claims. A withdrawal is a label, not a feature: no feature may use a withdrawal after the claim's t0.

**7. Checks.** No human check (team decision 2026-11-12). The automated checks are the quote grounding above, the counts of answers by
status, answer and scope (`summary.json` of the classifier, the label run manifest), and the gates of item 5. The classifier's accuracy and
the phrase list's recall are not measured and are stated as limits.

## Consequences
- `src/resolve` adds `withdrawal_scan.py`, `withdrawal_classify.py`, `withdrawn.py`, two phrase lists, a classifier config and prompt, and
  tests; `pyyaml` is added to its dependencies. Schemas v1 and v2 are unchanged (byte-identical on the sample).
- Consumers: the predictor (M3-04 / M4-01, longtimenos) and the API (juyuanjuyuan) read `withdrawn` as `not_fulfilled` (ADR-0035) when they
  switch to a `label_store_v3` run.
- Cost: one LLM call per candidate (a few hundred) on the M3-01 owner's Claude school account, as the extraction runs.
- Known limits, to be stated wherever results are shown: the coverage limit in Context; the phrase list's recall; the classifier's
  unmeasured errors; claims whose withdrawal was announced only on a call or in a release outside `raw/` keep their outcome verdict.

## Rollback plan
The rule is code plus a versioned phrase list, a classifier config and a prompt. Earlier label runs stay published; dropping this rule means
publishing the next label store without it (a new run id). The label store keeps `verdict_without_withdrawal`, so every rate can be
recomputed without withdrawals. A changed phrase list, prompt or config is a new hash and a new label run.

## Amendments
- 2026-11-12 (ewu18, M3-01 owner): in schema `label_store_v4` the same rule also withdraws the directional verdict of ADR-0027
  (`dir_verdict`, with its own `*_without_withdrawal` and `dir_withdrawal_*` columns); see ADR-0027's amendment.

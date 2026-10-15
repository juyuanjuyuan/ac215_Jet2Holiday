# ADR-0007: Claim scope: log every forward-looking statement, score it in tiers

- Status: proposed (a scope change under AGENTS.md section 6 item 1; needs a team decision and a TF check before anything is scored outside GAAP/XBRL)
- Date: 2026-10-14
- Raised by: the team (idea), longtimenos (this proposal); work log entry "Claim scope tiers proposal" in `docs/worklog/longtimenos/`
- Decided by: _pending_. Decision register: D18 (proposed).

## Context
**The team's idea.** Treat every forward-looking statement in a company's official filings as a sample, not only financial figures that can be checked against GAAP/XBRL. Examples: "we plan to increase our investment in AI", "we expect to open 500 stores".

**The current rule** (AGENTS.md section 5, from both proposals): GAAP/XBRL-checkable claims only. Non-GAAP and operational claims are logged and **not scored**. Resolution has one source of truth: first-reported XBRL facts.

**Facts that matter for the decision:**

| Fact | Number | Source |
|---|---|---|
| Rule-flagged candidate sentences (`is_candidate_fls`) in `processed/proc_20261002_r2` | 145,546; **134,416 (92%) have no in-scope metric** | `sentences.parquet` |
| The candidate rule is not restricted to financial metrics | `is_candidate_fls` = forward-looking cue and not safe harbor | `src/process/features.py` |
| Seed set `annotations/seed_v0` (500 sentences) | stratified by form x section x metric x tier with equal quotas: 194 no-metric, 171 revenue, 135 gross margin | `src/process/seed.py` |
| M2-04 manifest v1 (188 rows) | 76 no-metric, 61 revenue, 51 gross margin; weights map back to the candidate frame | `data/annotation/m2_04_manifest_v1.json` |
| Guideline v1 and ADR-0006 rule 3 | already label every forward-looking sentence `yes`, including non-financial plans (metric `none`, reason `out_of_scope_metric`) | `docs/annotation/guideline.md` |
| Whole-document trial, two 8-K releases | 23 propositions, **4 scorable** against XBRL | `docs/evidence/ms2/doc_level_trial.md` |
| Unused pre-2025 seed rows, accession-disjoint from the manifest | 186 (70 no-metric, 76 revenue, 40 gross margin) | `annotations/seed_v0` minus manifest v1 |

The project therefore **already collects** all forward-looking statements. The open question is whether, and how, to give the non-XBRL ones a verdict.

## What scoring everything would cost
1. **No objective source of truth.** XBRL verdicts follow fixed rules. "Plan to increase investment" needs a reader's judgment of later text, and two readers may disagree.
2. **Silence is not failure.** Companies report what they achieved and stop mentioning what they did not. Verdicts read from later disclosures would overstate fulfillment. This is the selection bias the project has to report, and it would get larger.
3. **Many statements cannot be decided** (no period, no size, no base): mostly `indeterminate`.
4. **Label noise reaches the only learned model.** Outcome prediction (ADR-0005) learns from verdicts.
5. **Scale.** At about 4 scorable out of 23 per release, the roughly 4,000 filings give tens of thousands of non-XBRL propositions. Each needs the company's later 10-Q, 10-K and 8-K text. That is an automated LLM pipeline with API spend (D5 caps), not hand work.
6. **The agent cannot be the judge of record.** Verdicts by the coding agent, or by any LLM, are usable only after their accuracy is measured against human verdicts, and each must cite later filing text. A model's memory of what happened is not evidence.

## Options
1. **Keep the current scope.** Log all statements; score XBRL-checkable ones only. Cheapest and cleanest, but most statements stay unscored.
2. **Score everything,** with an LLM judge reading later filings. Widest coverage, but subject to every cost above. The main result would rest on subjective labels.
3. **Tiers (proposed).** Log everything, and score in separate, never-pooled tiers:

| Tier | What | How it is resolved | Reported as |
|---|---|---|---|
| T-core | Revenue, gross margin, capex (GAAP) | First-reported XBRL facts; rules unchanged | The main result. **The only labels for the outcome predictor.** |
| T-core-dir | Qualitative directions that map to an XBRL concept: "increase R&D investment" -> R&D expense yoy; "higher capital spending" -> capex yoy | XBRL, direction only | Inside the main result, flagged as direction-only |
| T-ext | Quantified operational or non-GAAP claims whose number a later filing reports: stores opened, units shipped, subscribers, headcount, non-GAAP measures | Later filing text: the verdict must quote the reported number and its source sentence, otherwise `indeterminate`. LLM-assisted, validated against human verdicts | A separate table with its own sample sizes and its own selection-bias caveat |
| T-log | Vague or qualitative statements ("continue to invest for long-term growth") | Not resolved | Descriptive only: the share of each company's statements that can be checked at all, by type |

## Decision (proposed)
- **Option 3.**
- **T-core** continues as today.
- **T-core-dir** adds direction-only metric families (R&D and SG&A expense, capex direction). That is itself a scope change, so it starts only with this decision. Its resolution rules are the existing XBRL ones.
- **T-ext** starts only if a resolution pilot (plan step S3) passes its go criteria. Until then T-ext statements stay in T-log.
- Nothing outside T-core feeds the outcome predictor.

## Do we need to regenerate the samples? No

| Artifact | Regenerate? | Why | Action |
|---|---|---|---|
| `processed/` sentences (1.67M) | no | All sentences are kept; nothing was filtered by metric | none |
| Rule candidates (`is_candidate_fls`) | no | Not metric-restricted (92% no-metric). They miss outlook table rows, but document-context extraction (ADR-0006) does not depend on them | none |
| Seed set `seed_v0` | no | Already holds 194 no-metric rows; never overwritten (append-only) | none |
| M2-04 manifest v1 and the pilot labels | no | The guideline already labels every forward-looking sentence, and the weights already map back to the whole candidate frame | none; the final report adds a table by tier |
| Guideline | small addition | Annotators should record what an operational claim measures | v2: `metric_text` must name the measure ("stores", "units shipped"); no new column |
| Few-shot examples v1 (draft) | no | They already include non-financial plans and operational numbers | Review adds a `tier` tag; add 1-2 T-ext examples if the pilot goes ahead |
| Schema v0 | additive only | Tier is derived by code | Optional field `scope_tier` (`core`, `core_dir`, `ext`, `log`), set by a rule from family, basis, unit and metric text; stays v0 (ADR-0004 rule) |
| Extraction outputs | nothing exists yet | M2-05 has not run | none |
| Raw EDGAR, XBRL, CRSP | no | Later filings for T-ext are already in `raw/edgar/` | none |
| Held-out set (2025+) | not touched | The pilot uses pre-2025 claims only | none |

**New samples are needed only for two things:**
- the resolution pilot (S3);
- if T-ext goes ahead, a T-ext audit sample (S6).

Both are drawn from data we already have, as new versions; nothing is overwritten.

## Plan

| Step | What | Output | Who | Gate |
|---|---|---|---|---|
| S0 | Team reads this ADR and agrees on option 3 or another; ask the TF whether a separate T-ext table fits the proposal | decision recorded here and as D18 in the roadmap register | team; longtimenos asks the TF | |
| S1 | Tier rule: a function mapping each proposition (family, basis, unit, `metric_text`) to `scope_tier`; optional schema field; tests | `src/extract/` + schema Changes row | agent | offline tests |
| S2 | T-core-dir mapping list: qualitative phrases -> XBRL concept + direction (R&D, SG&A, capex; headcount is not in XBRL, so it is T-ext) | `docs/annotation/` table, reviewed by the resolve owner (TBD) | agent drafts, team reviews | |
| S3 | **Resolution pilot** (design below) | `docs/evidence/resolution_pilot.md` | two humans + agent as a third reader | go / no-go for T-ext |
| S4 | If go: T-ext resolver design (retrieval over later filings of the same CIK, evidence quote required, `indeterminate` default) and an API cap under D5 | ADR-0008 + a plan task | resolve owner | D5 cap approved |
| S5 | Reporting: the per-company track record shows T-core and T-ext side by side, never pooled; T-log shares as a descriptive table | the reporting plans | | |
| S6 | If go: T-ext audit sample (human verdicts on about 100 claims, accession-disjoint from the pilot) to measure the resolver's accuracy | new manifest version | | |
| S7 | If no-go: T-ext stays T-log; record the pilot numbers here (rejected, with evidence) | this ADR | | |

### S3: resolution pilot design
- **Sample.** 50 propositions from pre-2025 filings, drawn from the 186 unused seed rows plus their filings' outlook sections.
  - Stratified: 20 quantified operational, 10 non-GAAP numeric, 10 qualitative-direction, 10 vague.
  - Accession-disjoint from M2-04 manifest v1 and examples v1. Fixed seed. The manifest is versioned in `data/annotation/`.
- **Protocol.** Each reader gets the claim, `t0` and the target period, and searches the company's later filings in `raw/edgar/` (no web, no AI for the human readers).
  - Each reader records: verdict (`fulfilled`, `not_fulfilled`, `withdrawn`, `indeterminate`), the evidence quote and accession, and the minutes spent.
  - Two humans read independently. The agent reads the same 50 with the same rules, blind to the humans' answers.
- **Measures (per stratum):**
  - human-human agreement and kappa;
  - share `indeterminate`;
  - median minutes per claim;
  - agent-vs-adjudicated accuracy;
  - how often a quote was found.
- **Go criteria for T-ext** (proposed; fix them before the pilot starts):
  - on the quantified strata, human kappa >= 0.6, `indeterminate` <= 40%, agent accuracy >= 85%;
  - otherwise no-go, or narrow to the strata that pass.

## Consequences
- Easier: the team's wider view is kept without weakening the main result; the T-log shares are a finding of their own.
- Harder: two more reporting tables; a second resolver if T-ext goes ahead; API spend under D5.
- **If option 3 is accepted,** AGENTS.md section 5 "Scope" changes from "Non-GAAP and operational claims are logged and not scored" to "... are logged; quantified ones may be scored in a separate tier (ADR-0007) and never pooled with GAAP/XBRL results or used as predictor labels". This edit is part of the decision PR.

## Rollback plan
Tiers are a derived field. Dropping T-ext removes one table and one resolver. T-core and the predictor are unaffected, because they never read T-ext.

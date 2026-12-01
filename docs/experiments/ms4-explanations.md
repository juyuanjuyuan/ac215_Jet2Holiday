# M4-10 explanations of every served probability: bake-off, arms and batch (2026-11-30 to 2026-12-01)

- Plan: `docs/plans/milestone4/10-probability-explanation-rag.md` (M4-10.5, M4-10.6, M4-10.7).
- Decision: ADR-0049 (D19). Code: `src/explain/` (method in `src/explain/README.md`).
- Work log: `docs/worklog/paranxia919/1130.md`, `docs/worklog/paranxia919/1201.md`.
- Evidence: `docs/evidence/ms4/explain/` (bake-off reports, the batch check, the drivers summary, the inputs summary).

No held-out claim is explained or read. The facts come from a serving bundle built with `INCLUDE_HELDOUT=0`, and `facts.py` refuses
any scored held-out row. No verdict is shown to the LLM.

**Not investment advice.** A missed guidance is not an accusation of bad faith.

## Inputs

| Input | Version |
|---|---|
| label store | `labels_20261126_r5` |
| serving run | `serving_20261126_r2` (manifest sha256 `694b4d5c…`) |
| processed run (retrieval corpus) | `proc_20261126_r5`, `sentences.parquet` sha256 `2873dc30…` |
| B2p bundle (drivers) | `m401_B2p_frozen_20261123_r1` (TabPFN v2, `tpfnt_dyn_xg`) |
| facts | `facts.jsonl` sha256 `129da51b…`; inputs with passages and drivers sha256 `e9f8e62c…` |
| LLMs | `claude-sonnet-5-5` (released 2026-09-28) and `claude-opus-5-5` (released 2026-09-22), both with a June 2026 training-data cutoff, run by `claude -p` at effort medium with a JSON schema |

The claims explained are the 16,446 with a probability the API shows:
- 15,844 with the development base rate of their metric family;
- 602 live claims with the B2p dynamic probability, from 327 first issues.

Retrieval found 82,186 passages, up to k = 5 per claim. The BM25 filter keeps sentences accepted on a day before `t0`, or from the
claim's own filing, and never the claim sentence. It is applied before ranking.

## Drivers (M4-10.3)

B2p is TabPFN, which has no built-in attribution, so drivers come from occlusion (ADR-0049). For each of the 327 latest snapshots, each
of six input groups is set to the context's typical value, and the change in p is recorded. A group is listed when it moves p by at
least 0.02.
- **Rows:** 1,962 (snapshot x group); 660 listed.
- **Per dynamic claim:** 0 drivers for 153 claims, then 122 / 113 / 111 / 71 / 32 claims with 1 / 2 / 3 / 4 / 5 drivers.
- **Most frequent:** guidance context, lowers 222 and raises 190; what was already reported, lowers 215; time elapsed, raises 120 and
  lowers 102.
- **Agreement with the served p:** the local B2p (macOS) reproduces the served p (Linux) within 0.0086 (median 0.0002).
- **Batch-size effect:** TabPFN's p moves with the size of the predict batch, by up to 0.0099 between one call of 327 rows and one of
  2,289. Each effect is a difference inside one call, so the effect is not shifted by this.

Driver sign agreement (M4-10.6) holds by construction: the object's drivers are copied by code from `drivers.parquet`, and the text
receives them as inputs.

## Bake-off and rule (M4-10.5)

**Sample.** 30 claims, seed 20261130: 20 development base-rate claims stratified by family, and 10 B2p live claims.

**Judge.** Opus 5.5, blind to the strategy, scores each distinct text from 1 to 5 on four criteria: faithfulness to the inputs, support
by the cited text, clarity, and the wording rule.

**Strategy rule,** written in the config before the run:
1. keep the strategies whose shipped texts all pass the validators and whose mean judge score is within 0.3 of the best;
2. among them, take the fastest;
3. a tie within 10 % goes to the one with fewer tokens.

**Ship rule (M4-10.6),** applied by `run.py report`: the picked strategy ships if its mean faithfulness is not below the template's.

Two prompt versions were run on the same sample: v1, and v2, which adds plain-word rules. v2 is the shipped configuration. Every
variant tried is reported.

### v2 (shipped), all 30 claims

| strategy | first pass | LLM text shipped | shipped texts pass | judge mean | faithfulness | s / claim | tokens / claim |
|---|---|---|---|---|---|---|---|
| **cascade Sonnet, then Opus** (picked) | 0.933 | 0.967 | 1.0 | 4.33 | 4.60 | 5.2 | 3,691 |
| Sonnet draft + Opus edit | 0.933 | 1.0 | 1.0 | 4.43 | 4.90 | 12.0 | 7,184 |
| Sonnet alone | 0.933 | 1.0 | 1.0 | 4.39 | 4.67 | 5.3 | 3,819 |
| Opus alone | 0.933 | 1.0 | 1.0 | 4.24 | 4.17 | 8.6 | 4,095 |
| arm: Sonnet without retrieval | 0.900 | 1.0 | 1.0 | 3.46 | 2.60 | 4.7 | 3,379 |
| arm: template | 1.0 | 0 | 1.0 | 3.53 | 3.20 | 0 | 0 |

The rule picks the cascade, and the ship rule holds (faithfulness 4.60 against 3.20 for the template), so LLM + RAG ships.
- **Cascade vs Sonnet alone.** The two differ only where Sonnet's first text failed. Single Sonnet regenerates with Sonnet, while the
  cascade calls Opus. On one dynamic claim both models failed, so the cascade shipped the template (0.967).
- **Without retrieval.** Sonnet without passages scores lowest on faithfulness: the judge marks claims about the guidance that no input
  supports.
- **Template.** The judge marks it down for naming the "frozen B2p model", which is jargon absent from the inputs, for citing no
  passage, and for not saying why p differs from the company's record.

### v2 by source

| strategy | base rate (20): judge / faithfulness / s | dynamic (10): judge / faithfulness / s |
|---|---|---|
| cascade | 4.59 / 4.90 / 5.0 | 3.83 / 4.00 / 5.7 |
| edit | 4.63 / 5.00 / 12.8 | 4.03 / 4.70 / 10.2 |
| Sonnet | 4.59 / 4.90 / 5.0 | 4.00 / 4.20 / 6.0 |
| Opus | 4.59 / 4.60 / 8.3 | 3.55 / 3.30 / 9.1 |
| without retrieval | 3.70 / 2.85 / 3.6 | 2.98 / 2.10 / 6.9 |
| template | 3.60 / 3.05 / 0 | 3.38 / 3.50 / 0 |

Dynamic claims are harder: they have drivers to explain, and the judge often asks for driver sizes the inputs do not give in words. On
the dynamic half alone, the edit strategy scores best, at about twice the time.

The strategy was applied per source as the work went: the base-rate batch started after the base-rate half of the bake-off and before
the dynamic half. The full-sample rule above picks the same cascade, so the choice did not change.

### v1, all 30 claims

| strategy | first pass | judge mean | faithfulness | s / claim | tokens / claim |
|---|---|---|---|---|---|
| cascade (picked) | 0.867 | 4.07 | 4.10 | 6.1 | 3,757 |
| edit | 0.900 | 4.25 | 4.83 | 11.8 | 6,831 |
| Opus | 0.967 | 4.23 | 4.10 | 8.2 | 3,751 |
| Sonnet | 0.867 | 4.08 | 4.17 | 6.0 | 3,987 |

v1's template texts were not judged. The judge's v1 notes (jargon, and not saying that a base-rate probability ignores the company's own
record) led to v2.

## Batch (M4-10.7), cascade with prompt v2

| | base rate | dynamic |
|---|---|---|
| explanations | 15,844 | 602 |
| Sonnet's first text passes | 15,710 (99.2 %) | 545 (90.5 %) |
| Opus needed | 134 | 57 |
| template fallback | 1 | 0 |
| median seconds per claim | 4.0 | 3.4 |
| median words | 100 | 104 |
| median citations | 3 | 2 |

Validator failures of first texts, all caught before shipping:
- base rate: `after_as_of` 117, `numbers` 26, `advice` 1;
- dynamic: `after_as_of` 57.

Of the `after_as_of` failures, 22 were hindsight phrasing ("turned out", "later reported"); the rest named a year after the as-of
year. On dynamic claims the year was 2027 in 56 cases: a passage, accepted before `t0`, gave fiscal-2027 plans. So the year check is
conservative. It rejects some texts that only repeat what a point-in-time passage says, and those go to Opus or the template. The one
template (a base-rate claim) failed twice on years (2035, then 2028) quoted from a passage.

`run.py check` validates every line against `schema/explanation.schema.json`. It checks that the probability block and the threshold
equal the facts byte for byte, and re-runs the validators on each shipped LLM text. Result (`docs/evidence/ms4/explain/check.json`):
16,446 explanations for 16,446 claims, 16,445 `llm` and 1 `template`, **0 errors**. The file `explanations.jsonl` has sha256
`7ff1d66c…` (full value in `docs/evidence/ms4/explain/explanations.sha256`). It is published create-only at
`gs://claimledger/explanations/explain_20261130_r1_p2/`; the downloaded copy has the same sha256.

## What this does not show

- **Judge bias.** The judge is Opus 5.5, one of the two generators. On the v2 sample it scored Opus's own texts below Sonnet's, but a
  same-family judge is not independent. The scores are relative, for choosing a strategy, not a measure of quality.
- **Hindsight.** Both LLMs' training data ends in June 2026, after every development claim's outcome. Retrieval is point-in-time and the
  validators reject hindsight phrasing and later years, but they cannot show that a text was not shaped by what the model remembers.
- **No human audit.** The plan's 40-claim two-rater audit was cut by the team, so there is no human faithfulness score.
- **Run history.** On 2026-11-30 the machine's temporary folder was cleared mid-run. The first bake-off numbers in the work log are from
  that lost run; every number here is from the rerun.
- **Stale cache.** A new serving or label run makes the cached explanations stale. The API then serves its own template (README,
  "Output for the API").

# MS2 extraction baselines: protocol, runs and next iteration (M2-05)

Course item C2.5: baseline scripts, documentation of datasets, key hyperparameters and model versions, experiment logs with early results
and the planned next iteration. Plan: `docs/plans/milestone2/05-baseline-extraction.md`. Code: `src/extract/` (README there).
Owner: longtimenos. Work log: `docs/worklog/longtimenos/1009.md` (entry "M2-05: extraction baselines ...").

> Not investment advice. A "not fulfilled" or "not forward-looking" label on a company's sentence is a statement about text, not about good faith.

## 1. Protocol (written 2026-10-09, before any gold label exists)

**Question.** How well do cheap extractors turn a candidate sentence into the three decisions the rest of the pipeline needs:
- T1: is it forward-looking;
- T2: which metric family;
- T3: which direction.

The LoRA proposition generator (M3-02) must beat these numbers.

**Data.**
- Evaluation set: the annotation seed set `annotations/seed_v0/seed_candidates.jsonl` (500 sentences) from processed run `proc_20261002_r2`.
- Gold: the M2-04 labels once they exist. Two annotators; the adjudicated label is scored.
- Every metrics file records the gold file and the sha256 of every input (`metrics.json` → `data_versions`).

**Sampling frame and what it allows.**
- The seed set was drawn only from rule-flagged candidates (`is_candidate_fls`), with equal quotas per stratum `(form, section, in_scope_metric, pre_tier)` and round-robin over years (`src/process/seed.py`).
- So:
  1. **No population recall.** Forward-looking sentences the rules never flagged are not in the frame. "Recall" below is recall within the candidate frame, and is labelled so.
  2. **Pooled numbers are re-weighted.** Each sentence has weight `available / quota` of its stratum (`qc/seed_strata.json`). Unweighted numbers and per-stratum counts are shown next to them.
  3. B0 (rules) says "forward-looking" for every seed sentence by construction. Its T1 precision is the share of rule-flagged candidates that are truly forward-looking.

**Tasks and metrics.**

| Task | Scored on | Metrics |
|---|---|---|
| T1 forward-looking (positive = yes) | every labelled sentence | weighted accuracy; precision, recall-within-frame, F1 per class |
| T2 metric family (`revenue`, `gross_margin`, `capex`, `other`, `none`) | sentences gold-labelled forward-looking | weighted accuracy; per-class precision / recall-within-frame / F1; macro-F1 |
| T3 direction (`increase`, `decrease`, `flat`, `none`) | sentences gold-labelled forward-looking | same as T2 |
| Schema validity | every prediction | share of records valid against `src/extract/schema/proposition.schema.json` |

**Intervals.**
- 95% percentile intervals from a cluster bootstrap that resamples accessions (whole filings) with replacement.
- 1,000 draws, seed 20261009 (`src/extract/config/extract.yaml`).
- Sentences from the same filing are not independent.

**Rules that keep this honest.**
- Nothing is fitted on the sentences it is scored on. The adapted baseline (M2-05.7) uses 5-fold cross-validation grouped by accession.
- Every variant that is run gets a row in section 2, including the bad ones.
- The gold set is the only labelled set in MS2. Any choice tuned on it is reported as such; MS3 builds an untouched check set before claiming improvements.
- B2 (zero-shot LLM) is a pretrained model that may have seen these public filings. Extraction does not use outcomes, so contamination matters little here, but it is stated with the result.
- Report by section: FinBERT-FLS was trained on 10-K MD&A sentences, and most quantified revenue guidance is in press releases.

**Decision rule for "good enough to hand to M3-02".** None is set: MS2 measures, it does not select. M3-02 must beat the best of B0, B1 and the adapted B1 on T1-T3, with intervals that do not overlap, or say that it does not.

## 2. Runs

One row per run; all runs are kept. Outputs are in `ingest_outputs/extract_runs/<run_id>/` on the machine that ran them (gitignored).
`metrics.json` there holds the full record: config, seed, input hashes, code commit, environment, model id and revision.

| Run id | Date | Baselines | Data | n | Labelled | Schema valid | Forward-looking | Wall time | Code | Cost |
|---|---|---|---|---|---|---|---|---|---|---|
| `ext_20261009_b0only` | 2026-10-09 | B0 | proc_20261002_r2, seed_v0 | 500 | 0 | 500/500 | 500 (by construction) | 0.05 s | branch `longtimenos/extract-m2-05-baselines`, uncommitted tree | 0 |
| `ext_20261009_r1` | 2026-10-09 | B0, B1 | same | 500 | 0 | 500/500, 500/500 | B0 500, B1 260 | B1 36.2 s (incl. first model load), CPU, Apple M5 Pro, macOS | same | 0 (public model, CPU) |
| `ext_20261009_r2` | 2026-10-09 | B0, B1 | same | 500 | 0 | 500/500, 500/500 | B0 500, B1 260 | B1 15.9 s | same | 0 |
| `ext_20261009_docker` | 2026-10-09 | B0, B1 | same | 500 | 0 | 500/500, 500/500 | B0 500, B1 260 | B1 27.5 s, image `claimledger-extract:dev` (linux/arm64, Python 3.13.16, torch 2.14.1+cpu) | same tree; no git in the image | 0 |

Determinism: `python -m src.extract.run --compare ext_20261009_r1 ext_20261009_r2` → both prediction files **byte-identical**.
Across platforms (macOS run `r1` vs the Linux container run `docker`):
- B0 is byte-identical.
- B1 differs in 55 records, only in the probabilities, by at most 2e-6 (the last of the 6 rounded decimals). 0 decisions change and no other field differs.

The reproducibility claim is therefore: identical on the same platform, decision-identical across platforms.

**Model versions and key settings.**
- B1 model: `yiyanghkust/finbert-fls` at revision `443586dc31c765c0aaf1c4daaed8cf3643c92fa5`. Settings: `max_length` 256 tokens (4 of 500 sentences truncated), batch 32, 1 CPU thread, eval mode.
- Software: torch 2.14.1, transformers 5.19.0, tokenizers 0.23.3, Python 3.12.14.
- License: the model card declares none; the authors' repository `github.com/yya518/FinBERT` is Apache-2.0. The weights are never committed or put in an image.

## 3. Early results without labels (what can be said today)

These are counts, not accuracy. No gold label exists yet.

**Forward-looking decision.** B1 (FinBERT-FLS) calls 260 of the 500 rule-flagged candidates forward-looking (212 `specific`, 48 `non_specific`). It rejects 240.
Agreement with B0 is therefore 52%. By section, B1 rejects:

| Section | n | B1 says not forward-looking |
|---|---|---|
| press_release | 122 | 87 (71%) |
| mdna | 231 | 93 (40%) |
| press_release_outlook | 118 | 48 (41%) |
| body_only | 29 | 12 (41%) |

Among B0's 110 tier-3 sentences, B1 sends 42 to tier 0.

**What the disagreements look like.** These are our readings of individual sentences, not labels.
- B1 misses terse guidance in press releases, which is out of its 10-K MD&A training domain. Example: "For fiscal 2018, forecasting revenue growth of 5% to 6%, adjusted diluted earnings per share growth of 2% to 4%" gets `not_fls` with probability 0.92.
- B0 flags results that only mention expectations or outlook words. Examples: "Gross margin of 58.9% was up 0.9 points from expectations", and non-GAAP reconciliation boilerplate.

**Field distributions of the rule parser (same for B0 and B1).**
- Metric family: revenue 174, gross_margin 135, other 126, none 36, capex 29.
- Direction: increase 248, none 130, decrease 99, flat 23.
- Comparison: unspecified 460, yoy 19, level 18, qoq 3. The comparison base is almost never parsed: this is the field the proposal says matters most.
- Magnitude: stated 211, imputed 9, none 280.
- Basis: unclear 368, non_GAAP 124, GAAP 8. The non-GAAP rule fires on any "adjusted" or "excluding" in the sentence, so it over-calls.

## 4. Not run yet, and why

| Item | Waiting for | Plan task |
|---|---|---|
| Scores T1-T3 with intervals for B0, B1 | gold labels (M2-04, frozen 10-14) | M2-05.5/.6 |
| B2 zero-shot LLM | decision D5: provider, model, spend cap | M2-05.4 |
| Adapted baseline (fine-tune the FinBERT-FLS head on the gold T1/T2 labels, 5-fold CV grouped by accession) | gold labels | M2-05.7 |
| Error analysis: five largest failure classes with 3 examples each | gold labels | M2-05.8 |

## 5. Planned next iteration

1. When M2-04 freezes the labels:
   - `python -m src.extract.run --run-id ext_<date>_gold --baselines b0,b1 --gold <gold.jsonl>`;
   - add the T1-T3 table with weighted and unweighted numbers, per-section numbers and intervals.
2. Adapt B1 (M2-05.7): first a logistic-regression head on frozen FinBERT embeddings (cheap, CPU), then full fine-tuning of the classification head if time allows. Report both.
3. B2 after D5: one prompt, schema v0 via structured output, temperature 0, previous/next sentence as context, a 20-sentence dry run first; cost recorded.
4. Error analysis (M2-05.8). Feeds M3-02. Candidates already visible:
   - terse press-release guidance;
   - backward-looking "versus expectations" sentences;
   - the comparison base (almost never parsed);
   - multi-number sentences (B0 takes the first number);
   - the over-broad non-GAAP rule;
   - level guidance without a direction word (`level_guidance_flag`).

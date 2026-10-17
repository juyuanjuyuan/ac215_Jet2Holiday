# Outcome prediction baselines: protocol (M2-09)

Owner: ewu18. Plan: `docs/plans/milestone2/09-outcome-llm-baseline.md`. Work log: `docs/worklog/ewu18/1017.md`.
Written 2026-10-17, before any baseline was scored. A change to this protocol after scoring is recorded in its change log with the reason, and every earlier variant stays reported.

Not investment advice. A guidance miss is not an accusation of bad faith: guidance is an estimate made under uncertainty.
No person checked the extraction output (ADR-0010 rejected); extraction errors pass into the claims and the verdicts unmeasured.

## 1. What is predicted

For a revenue guidance claim issued at its EDGAR acceptance time `t0`, the baselines predict, using only information public at `t0`:

- **the realized value** of the guided quantity (first-reported XBRL, from resolver v0), and
- **whether the claim is fulfilled** (`fulfilled` vs `not_fulfilled` under rule `resolve_v0`, ADR-0012).

Labels are the resolver's `realized` and `verdict`. They are read only by the scorer, never by a baseline for the claim it predicts.

## 2. Data

- Input: `resolved_v0.parquet` of `gs://claimledger/labels/resolve_v0/` (layer `verdicts` in `data_versions.yaml`), rule `resolve_v0`, built from `extractions/ext_doc_v1` and `processed/proc_20261002_r2`. Every run records the file's sha256, `processed_run` and `rule_version`.
- **Development only.** Rows are read with the filter `t0_date < 2025-01-01` applied by the reader, so no held-out row enters memory. The held-out test (t0 from 2025-01-01) is used once, in M4-02.
- Scored rows: `verdict` in {`fulfilled`, `not_fulfilled`}. `indeterminate` rows are not forced into a class; their reasons are counted.
- **Purge:** a development row is kept only if `resolved_at < 2025-01-01` (AGENTS.md section 5). Purged rows are counted.

### 2.1 Claim identity

The extractor emits one record per mention, and the duplicate merge of ADR-0006 is not done, so the same guidance appears several times (chunk overlap, a table row and a sentence, the same guidance repeated in a later filing).
A **claim** is one value of the resolver's key: (`cik`, `target_label`, `quantity`, `op`, `guided_low`, `guided_high`). Rows with the same key have the same realized value and verdict (checked; a conflict is counted and the claim dropped).
Each claim keeps its **first issue**: the row with the earliest `t0_date` (ties: smallest `accession`, then `proposition_id`). That row's `t0_date` is the claim's `t0`. A later reaffirmation of the same guidance is not a new claim.

### 2.2 Time folds

Claims are assigned to the calendar year of their `t0`. Evaluation years are 2018 to 2024; claims issued in 2016-2017 are history only.
For evaluation year Y, the training set is every claim with `t0 < Y-01-01` and `resolved_at < Y-01-01` (purged at the fold start). Every baseline is scored on the same pooled evaluation set (all claims with `t0` in 2018-2024).

## 3. Baselines

Metric family: revenue (the only family resolver v0 scores). `quantity` is `level` (dollars), `yoy_pct` (percent), `qoq_pct` (percent) or `yoy_usd` (dollars).
For a claim, the **guidance midpoint** `m` is `(guided_low + guided_high) / 2`; single-number claims (`=`, `>=`, `<=`) have `guided_low == guided_high`.

| Id | Baseline | Prediction | Uses |
|---|---|---|---|
| B1 | always fulfilled | `p = 1`, label fulfilled | nothing |
| B2 | development base rate | `p` = share of fulfilled claims in the fold's training set; label fulfilled iff `p >= 0.5` | earlier folds |
| B3 | guidance midpoint | realized value = `m`; implied label from the resolver predicate | the claim only |
| B4 | prior surprise | `level`: `m x (1 + s)`; `*_pct` and `yoy_usd`: `m + s`, where `s` is the mean past surprise of the same company and quantity over claims resolved before this claim's `t0` (`level`: realized / midpoint - 1; `*_pct` and `yoy_usd`: realized - midpoint). Fewer than 2 such claims: falls back to `m` (counted). Implied label from the resolver predicate | company history before `t0` |

The implied label applies `src.resolve.rule.predicate` (with the claim's `tolerance`) to the predicted value, so a predicted value is judged exactly as a realized one would be. B3's implied label is fulfilled for every claim (the midpoint always meets the claim), so as a classifier B3 equals B1.

## 4. Metrics

- **Classification** (all evaluation claims): accuracy, recall and precision on `not_fulfilled`, and for the probabilistic baselines (B1, B2) the Brier score; AUC only where the prediction varies (B2, across folds).
- **Numeric** (`level` and `yoy_pct`; `qoq_pct` and `yoy_usd` have too few claims and are counted, not scored): `level` absolute percentage error `|pred - realized| / |realized|`, `yoy_pct` absolute error in percentage points; mean and median of each. B4's fallback share is reported.
- **Intervals:** 95 % percentile intervals from a bootstrap that resamples companies (claims of one company are correlated), 2,000 resamples, seed 20261017.
- **Breakdowns:** by `quantity`, by evaluation year, and by `doc_type`. Counts of every exclusion (`indeterminate` by reason, purged, conflicting duplicates, numeric-unscored quantities).

## 5. The LLM outcome baseline (frozen here, scored in M4-02)

An LLM may be scored on a claim only if its outcome became public after the model's documented pretraining cutoff (its release date when no official cutoff is published), with fixed weights, a passed knowledge probe and a disclosure in every reported score (AGENTS.md section 5, ADR-0013, proposed). Every held-out outcome is public from 2025 on, so a documented cutoff up to December 2024 makes a model eligible on the whole held-out test. No development claim is scored with an LLM (team decision of 2026-10-17).

- **Models (predeclared, both reported):** `gpt-oss-120b` and `gpt-oss-20b` (OpenAI, Apache 2.0). Official cutoff: "Our model has a knowledge cutoff of June 2024" (gpt-oss model card, section 2.4, https://deploymentsafety.openai.com/gpt-oss, published 2025-08-05). Post-training data dates are not published; every reported score says so.
- **Weights and serving:** the Hugging Face repositories `openai/gpt-oss-120b` and `openai/gpt-oss-20b` at a recorded revision (native MXFP4 weights), served either by the Vertex AI managed open-model API or by a recorded local runtime (vLLM or llama.cpp, version and quantization recorded). The serving choice is fixed here before any held-out access (D5, a **[SIDE EFFECT]** approved separately).
- **Format:** OpenAI harmony format; `Reasoning: medium` (the model default) for both models; the system message's `Current date` is the claim's `t0` date and its `Knowledge cutoff` line is left at the model's own value; **no tools** (no browser, no Python).
- **Inputs (known at `t0`):** the structured claim (company, `t0`, target period, quantity, unit, op, guided bounds, conditionality), the company's last reported revenue figures known at `t0` (`src.process.xbrl.as_of`), and its earlier claims resolved before `t0` with their realized values.
- **Output:** JSON `{"predicted_value": number in the quantity's unit, "p_fulfilled": number in [0, 1]}`, schema-validated; an invalid answer is counted as a failure, never dropped silently. The reasoning text is cached but never scored.
- **Decoding:** temperature 0 (or the serving stack's deterministic setting), one call per claim, full request and response cached with the prompt hash, model revision, serving stack, settings and token counts.
- **Development use:** a format and unit smoke test on at most 20 claims, never compared with realized values. **Scoring:** once, in M4-02 (M4-02.8), on the same held-out claims as the predictor and the numeric baselines, with exclusions counted.

### 5.1 Knowledge probe (gate before any held-out access)

Checks condition 4 of ADR-0013: the model should not know dated facts from after its stated cutoff.

- **Questions:** about 200 four-option multiple-choice questions plus an "I don't know" option, 5 to 10 per month from 2023-07 to 2026-06. Most are first-release US macro values from the team's approved `raw/macro/` snapshot (`macro_20261015_r1`, release-date aligned, ADR-0009), e.g. a month's unemployment rate or CPI change as first published; distractors are the true value shifted by fixed steps. The rest are dated public events with a cited source. **No question uses any of the 50 universe companies or any claim, filing or outcome of the project.** Questions, answers, sources and the generator are committed before the probe runs.
- **Runs:** each gpt-oss model with the settings above, plus Llama 3.3 70B (documented cutoff December 2023, released 2024-12-06) as a control whose accuracy should fall after its own cutoff.
- **Pass rule (fixed now):** accuracy on questions about months after the stated cutoff is not significantly above chance (one-sided binomial test at 5 % against 25 %, and the upper end of the 95 % interval at most 35 %), while accuracy before the cutoff is clearly above chance (otherwise the probe itself is not informative). A model that fails is dropped before held-out access and the failure is reported.
- **Limit:** a probe measures recall of dated facts; it cannot prove that no later information shaped the model. Reported with the scores.

## 6. Reproducibility

Command (from the repository root):

```bash
uv run --project src/predict python -m src.predict.run --resolved <path to resolved_v0.parquet> --out-dir <dir>
```

It writes `baselines_dev.parquet` (one row per evaluation claim with every baseline's prediction), `metrics.json` (config, seed, input sha256, processed run, rule version, code commit, counts, metrics) and `report.md`. The same input and seed reproduce the files byte for byte.

## 7. Change log

| Date | Change | Why |
|---|---|---|
| 2026-10-17 | First version | M2-09.1 |
| 2026-10-17 | Section 5: eligibility by documented pretraining cutoff (ADR-0013, proposed); gpt-oss-120b and gpt-oss-20b predeclared; harmony settings fixed; section 5.1 knowledge probe added. No baseline had been scored with an LLM | team discussion of 2026-10-17 |

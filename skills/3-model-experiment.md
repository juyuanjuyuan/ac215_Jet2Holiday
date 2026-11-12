---
name: model-experiment
description: Rules for extractor fine-tuning, outcome predictor, conformal calibration, selection correction and the trading-strategy test: splits, leakage, baselines, tracking, reporting.
---

# 3. Model and experiment

Applies to span extraction, proposition generation (LoRA), the outcome predictor, conformal layers, IPW / bounds, and the backtest.
The point of this project is that each stage can be shown wrong, so the protocol matters more than the score.

## 3.1 State the experiment in your work log entry

Hypothesis, the metric that decides it, the baselines it must beat, the data version (processed run id) and the split.
If you are choosing between tools the proposals disagree on (experiment tracker, serving stack, base model), that is an ADR, not a default.

## 3.2 Splits and leakage

- Split by **claim issue date**. Development: issued before 2025-01-01. Held-out test: issued from 2025-01-01.
- **Purge**: a development claim enters training only if its outcome was reported before the first test issue date.
- **Point-in-time features**: a company's track record at `t0` counts only claims resolved before `t0`. Macro and price features likewise.
- The held-out set is used once per frozen candidate, for the final evaluation. Model selection and tuning use development folds that respect time order.
- Claims issued in 2026 whose horizon has not passed are live claims, not test data.
- LLMs may have seen the realised outcomes in pretraining: evaluate them only on claims resolved after the model's documented pretraining cutoff (its release date when no official cutoff is published), under the conditions of ADR-0013 (fixed weights, disclosure that no knowledge probe was run), and say so in the result.
- Write a leakage check as a test (assert split boundaries, assert purge, assert no feature timestamp after `t0`).

## 3.3 Baselines that must be reported

Base rate per metric family; FinBERT-FLS plus rule-based proposition parsing; zero-shot LLM with the same output schema.
For the text-aware predictor, also the structured-feature quantile model. A model that always outputs the base rate has perfect
reliability and zero resolution: beating it is the bar.

## 3.4 Labels and data

- Training targets come from the resolver's verdicts (`fulfilled`, `not_fulfilled`, `withdrawn`, `indeterminate`). Do not force `indeterminate` into a class.
- Distilled labels (from a frontier model) are kept only if schema-valid and resolvable. The seed set (at most 500 spans) is double-annotated with Cohen's kappa reported; annotation exports are append-only in `annotations/`.
- Tier every claim by resolvability (3: direction + magnitude + explicit horizon; 2: direction only; 1: vague horizon; 0: boilerplate), and compare tiers on the same directional predicate.

## 3.5 Tracking and reproducibility

Every run records: config, seed(s), processed run id, code commit, metrics, and the artifact location. Seeds are explicit (grid: 2 base models x 3 LoRA ranks x 3 seeds, with and without distilled data). The same command and seed must reproduce the number within a stated tolerance.
GPU time is a **[SIDE EFFECT]**: the planning estimate is 50-70 A100-hours for the full grid; get approval before launching anything beyond a smoke test.

## 3.6 What to report

- **Extraction:** the automated checks (schema validity, quote grounding, verifier-call counts), by source type (8-K, 10-K/10-Q); no
  human-labelled set, so no number is called accuracy (team decision 2026-11-12: no human checks in the data part).
- **Resolution:** the automated checks (offline rule tests, byte-identical reruns, verdict counts by tier, reason and `verdict_source`);
  no human audit (same decision).
- **Calibration:** Brier score with Murphy decomposition, reliability diagram, ECE, by metric family and year.
- **Validity:** empirical conformal coverage and interval width overall, by family, by year. Use Mondrian conformal by metric family, shift-aware (time-weighted or adaptive) variants, and a novelty flag that answers "insufficient support" instead of a number. Do not assume exchangeability silently.
- **Selection:** naive fulfillment rate, IPW estimate (state the missing-at-random assumption), and assumption-free bounds, side by side.
- **Trading test:** every strategy variant tried, factor-adjusted alpha, turnover, net of costs, confidence intervals. Entry no earlier than the trading day after the filing's acceptance time. A null result is a result.

## 3.7 Anti-patterns

Tuning on the test set; reporting only the best variant; features built from `*_latest` values; random splits across time; a single
accuracy number for a pipeline with three layers; presenting a probability without its calibration evidence.

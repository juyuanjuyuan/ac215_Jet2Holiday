# MS4 held-out evaluation: results (M4-02.9)

Owner: juyuanjuyuan (M4-02). Protocol: `docs/experiments/ms4-heldout-protocol.md` (`ms4_heldout_v1`, frozen 2026-11-24) and
`src/eval/config/ms4_heldout.yaml`. Work log: `docs/worklog/juyuanjuyuan/1124.md`, entry "M4-02 held-out runs". Run records:
`docs/evidence/ms4/heldout/`.

**Status (2026-11-24):** candidate `a0` has run (attempt 1 of 1, `ok`). Candidates `b2` (B2 and B2p against B0) and `analyst` (the
ADR-0041 benchmark) have **not run yet**: they need I/B/E/S and CRSP and run on longtimenos' machine (protocol section 12). Their
sections are added when they run; nothing below changes then.

Not investment advice. A guidance miss is not an accusation of bad faith. Held-out claims and their verdicts are public in the app
(ADR-0025); the predictions for them were withheld until this evaluation. Nothing here selects or changes a model (protocol section 1).

## Summary

- **Value (A0, 561 claims, 96 companies):** the frozen t0 model beats both numeric baselines on the held-out test. Its MAE minus the
  guidance midpoint (B3) is -0.34 [-0.58, -0.14]. Its MAE minus the prior surprise (B4) is -0.42 [-0.89, -0.09]. On development the
  difference with B3 was -0.27 [-0.46, -0.09], so the sign holds out of sample.
- **Interval:** the 80% interval covers 0.78 [0.73, 0.84] of realized values, against 0.80 on development. The cell with the lowest
  coverage is the 50 original companies, at 0.73 [0.63, 0.83]. No claim had insufficient support.
- **Probability: A0 does worse than the base rate.** Its Brier is 0.132, against 0.113 for the development base rate B2. The
  difference is +0.019 [-0.000, +0.037], and +0.023 [+0.001, +0.046] for claims issued in 2025. The product-rule check (protocol section
  5; reported, not applied) fails, as on development.
- **Why the probability is worse:** A0 is under-confident. Its mean p is 0.745, but 0.879 of the claims were fulfilled. In every bin
  of the reliability table the share fulfilled is above the mean p. The held-out fulfilment rate is also above the development rate
  that B2 uses (0.797), so B2 misses too, but by less than A0. A0's p ranks claims only weakly: its mean p is 0.753 for fulfilled
  claims and 0.686 for missed ones.
- **gpt-oss-120b (552 claims it answered validly, all inside A0's set):** worse than A0 on both value and probability. A0 minus LLM is
  -1.64 [-2.79, -0.88] on MAE and -0.061 [-0.090, -0.031] on Brier. The LLM is also worse than both simple baselines: its MAE minus B3
  is +1.29 [+0.55, +2.44] and its Brier minus B2 is +0.082 [+0.050, +0.113].
- **Preprocessing (M4-02.4, rerun here):** the run covers all five extraction runs the frozen label run rests on. It finds 30,775
  held-out-period records in 3,036 filings. Every record passes the schema and provenance checks, and 30,774 quotes are grounded. These
  are automated checks only; no number here is an accuracy.

## 1. Counts (protocol section 6)

From A0's run record. A later run of `b2` or `analyst` reads the same rows and must record the same row counts.

| Held-out rows of `labels_20261123_r2` | Rows | `level` | `yoy_pct` | the 50 | the 300 |
|---|---|---|---|---|---|
| all | 29,696 | | | | |
| scored (revenue `level` / `yoy_pct`, resolved by the cut-off) | 981 | 570 | 411 | 305 | 676 |
| indeterminate (all `target_period_ended_before_t0`) | 72 | 47 | 25 | 14 | 58 |
| after the cut-off 2026-10-29 (prospective set, ADR-0036) | 0 | | | | |
| out of scope (other quantities and families) | 28,643 | | | 6,215 | 22,428 |

The out-of-scope rows include, among others: capex level 494, gross-margin level 97, `qoq_pct` 28, capex/revenue 19, gross-margin
YoY 15, capex YoY 7, gross-profit YoY 4, `yoy_usd` 3 and gross-profit level 2. The rest have no scored quantity.

Claims: the 981 scored rows form 562 claims, one per guidance (its first issue): 351 `level` and 211 `yoy_pct`.
- One claim is excluded and listed in `excluded.parquet`: `409633e04b4a7666e360#1`, `implausible_level`.
- 561 claims are modelled: 493 fulfilled, 60 not fulfilled and 8 withdrawn. The withdrawn claims count as not fulfilled in every
  probability metric (ADR-0035).
- 559 of the 561 enter the value metrics. The 2 left out are withdrawn claims without a reported value (decision D-2).
- Recorded checks: 0 claims with the operator swapped by sign, 2 with `tolerance_from_rule`, 0 with insufficient support.

LLM responses: there are 557 responses (553 valid). They match 556 claims, and 552 of those matches have a valid answer. One response
matches no claim of this label run.

## 2. Every candidate and attempt

| Candidate | Kind | Attempt | Status | Run (UTC) | Ledger |
|---|---|---|---|---|---|
| `a0` | `quantile_model` (`m401_A0_frozen_20261123_r1`, with B1-B4 and gpt-oss-120b) | 1 of 1 | ok | 2026-11-25 02:04:37 to 02:04:45 | `gs://claimledger/runs/heldout/ms4_heldout_v1/a0/attempt_1.{start,result}.json` |
| `b2` | `dynamic_model` (B2, B2p against B0) | not run | | | longtimenos' machine |
| `analyst` | `analyst_benchmark` (ADR-0041 item 4) | not run | | | longtimenos' machine |

No rerun is approved (`reruns: {}`).

The held-out access log (`ingest_outputs/heldout_access.jsonl`, on the operator's machine) has 4 lines:
- lines 1 and 2: the M3-05 API bundle builds of 2026-11-08 and 2026-11-09 (serving, not an evaluation);
- line 3: the input of the M4-02.8 LLM rerun of 2026-11-24;
- line 4: A0's attempt.

Earlier held-out scores, disclosed by protocol section 2:
- A1 and B2 on the research branch `longtimenos/predict-asof-research`;
- gpt-oss-120b on 2026-10-19 (ADR-0015, the 50 companies), with its numbers labelled as that run.

## 3. A0 and the baselines on the same claims

Every interval is a company-clustered bootstrap: 1,000 draws, seed 20261104, 95% percentile. Value metrics are in the target's units:
percent of the guidance midpoint for `level` claims and percentage points for `yoy_pct` claims.

| Model | Pinball | MAE | RMSE | 80% cov. | Width | Brier | ECE |
|---|---|---|---|---|---|---|---|
| A0 | 1.2644 [0.9335, 1.6575] | 3.0232 [2.2872, 3.8782] | 6.7954 [4.0926, 9.3984] | 0.7818 [0.7253, 0.8402] | 8.9193 [7.7504, 10.1877] | 0.1324 [0.1103, 0.1555] | 0.1341 [0.0880, 0.1822] |
| B1 always fulfilled | | | | | | 0.1212 [0.0798, 0.1714] | 0.1212 [0.0798, 0.1714] |
| B2 development base rate (0.797) | | | | | | 0.1132 [0.0886, 0.1430] | 0.0818 [0.0316, 0.1232] |
| B3 guidance midpoint | | 3.3632 [2.6295, 4.2435] | 6.8669 [4.4146, 9.3142] | | | | |
| B4 prior surprise | | 3.4480 [2.6583, 4.4538] | 7.2931 [4.7194, 9.8846] | | | | |

B4 falls back to the guidance midpoint for 3% of the claims, those with fewer than 2 earlier resolved development claims of the same
company and kind.

| Paired difference (same claims) | Estimate [95%] |
|---|---|
| A0 minus B3, MAE | -0.3401 [-0.5827, -0.1396] |
| A0 minus B4, MAE | -0.4248 [-0.8889, -0.0854] |
| A0 minus B2, Brier | +0.0192 [-0.0003, +0.0367] |

**Product-rule check** (protocol section 5): the rule asks whether A0's Brier minus B2 has a 95% interval entirely below zero. It
does not, so the check **fails**. The rule that decides what the app shows was applied on development (ADR-0028, M4-01 section 6),
and this result does not change it.

## 4. Breakdowns (protocol section 6)

| Cell | n (value) | Companies | Fulfilled / withdrawn | A0 pinball | A0 MAE - B3 | A0 80% cov. | A0 Brier - B2 |
|---|---|---|---|---|---|---|---|
| pooled | 561 (559) | 96 | 493 / 8 | 1.2644 [0.9335, 1.6575] | -0.3401 [-0.5827, -0.1396] | 0.7818 [0.7253, 0.8402] | +0.0192 [-0.0003, +0.0367] |
| kind `level` | 350 (349) | 74 | 314 / 5 | 1.2557 [0.9034, 1.7796] | -0.3852 [-0.6151, -0.1809] | 0.7679 [0.7008, 0.8288] | +0.0126 [-0.0044, +0.0282] |
| kind `yoy_pct` | 211 (210) | 48 | 179 / 3 | 1.2789 [0.7969, 1.8580] | -0.2650 [-0.5882, +0.0039] | 0.8048 [0.7123, 0.8894] | +0.0301 [-0.0053, +0.0616] |
| issue year 2025 | 449 (447) | 95 | 388 / 8 | 1.3652 [0.9780, 1.8585] | -0.3197 [-0.5675, -0.0937] | 0.7740 [0.7059, 0.8383] | +0.0230 [+0.0006, +0.0460] |
| issue year 2026 | 112 (112) | 42 | 105 / 0 | 0.8622 [0.6070, 1.1656] | -0.4212 [-0.6847, -0.1905] | 0.8125 [0.6916, 0.9151] | +0.0038 [-0.0093, +0.0173] |
| the 50 | 184 (184) | 24 | 176 / 3 | 0.7171 [0.5489, 1.0055] | -0.4331 [-0.8045, -0.1298] | 0.7337 [0.6267, 0.8259] | +0.0286 [-0.0052, +0.0539] |
| the 300, weighted by `inclusion_prob` | 377 (375) | 72 | 317 / 5 | 1.4985 [1.0759, 2.0296] | -0.2657 [-0.5562, -0.0282] | 0.7876 [0.7002, 0.8709] | +0.0160 [-0.0106, +0.0403] |
| the 350, unweighted (reference) | 561 (559) | 96 | 493 / 8 | 1.2644 [0.9335, 1.6575] | -0.3401 [-0.5827, -0.1396] | 0.7818 [0.7253, 0.8402] | +0.0192 [-0.0003, +0.0367] |

No cell has fewer than 30 claims, so every cell shows its metrics. Claims issued in 2026 have smaller errors (pinball 0.86, against
1.37 in 2025) and are nearly all fulfilled (105 of 112).

## 5. Probability: decomposition and reliability

| Model | Brier | Reliability | Resolution | Uncertainty | Within-bin |
|---|---|---|---|---|---|
| A0 | 0.1324 | 0.0310 | 0.0055 | 0.1065 | 0.0003 |
| B1 always fulfilled | 0.1212 | 0.0147 | 0.0000 | 0.1065 | 0.0000 |
| B2 development base rate | 0.1132 | 0.0067 | 0.0000 | 0.1065 | -0.0000 |

A0's p separates fulfilled from missed claims a little (resolution 0.0055). Its calibration error, however, is larger (reliability
0.031), so its Brier is worse than the constant base rate.

| A0: bin of p | n | Mean p | Share fulfilled |
|---|---|---|---|
| 0.0-0.1 | 2 | 0.025 | 1.000 |
| 0.2-0.3 | 2 | 0.279 | 1.000 |
| 0.3-0.4 | 12 | 0.365 | 0.917 |
| 0.4-0.5 | 14 | 0.464 | 0.857 |
| 0.5-0.6 | 63 | 0.562 | 0.825 |
| 0.6-0.7 | 100 | 0.647 | 0.760 |
| 0.7-0.8 | 148 | 0.753 | 0.865 |
| 0.8-0.9 | 117 | 0.845 | 0.932 |
| 0.9-1.0 | 103 | 0.932 | 0.981 |

B2 puts all 561 claims in one bin, with p = 0.797; 0.879 of those claims were fulfilled.

## 6. gpt-oss-120b (M4-02.8, protocol section 8)

The responses are the early ADR-0015 run (2026-10-19) plus the M4-02.8 rerun (2026-11-24), which used the same frozen setup and the
same prompt hash. They were scored inside A0's attempt. The common set and the LLM's full set are the same 552 claims, because every
valid answer is on a claim A0 scores.

| Model (552 claims, 96 companies) | MAE | RMSE | Brier | ECE |
|---|---|---|---|---|
| A0 | 3.0049 [2.2601, 3.8575] | 6.8153 [4.0789, 9.4272] | 0.1298 [0.1079, 0.1536] | 0.1424 [0.0940, 0.1907] |
| gpt-oss-120b | 4.6442 [3.3885, 6.2357] | 12.9788 [6.2635, 19.8446] | 0.1903 [0.1679, 0.2141] | 0.2726 [0.2268, 0.3177] |
| B2 | | | 0.1079 [0.0835, 0.1378] | 0.0907 [0.0404, 0.1318] |
| B3 | 3.3547 [2.6195, 4.2585] | 6.8881 [4.4099, 9.3408] | | |

| Paired difference (552 claims) | Estimate [95%] |
|---|---|
| A0 minus LLM, MAE | -1.6393 [-2.7887, -0.8784] |
| A0 minus LLM, Brier | -0.0605 [-0.0899, -0.0312] |
| LLM minus B3, MAE | +1.2894 [+0.5487, +2.4448] |
| LLM minus B2, Brier | +0.0824 [+0.0503, +0.1129] |
| A0 minus B3, MAE (this set) | -0.3498 [-0.5918, -0.1452] |
| A0 minus B2, Brier (this set) | +0.0219 [+0.0020, +0.0401] |

Eligibility rests on the documented pretraining cutoff (June 2024; ADR-0013). Post-training data dates are not published and no
knowledge probe was run, so the model may know some outcomes. Even so, its error is larger than that of the simple baselines.

## 7. A0 on development and on the held-out test

| A0 | n | Pinball | MAE | MAE - B3 | 80% cov. | Brier | Brier - B2 | ECE |
|---|---|---|---|---|---|---|---|---|
| development (rolling folds 2019-2024; model card) | 2,607 | 1.880 | 4.456 | -0.267 [-0.459, -0.090] | 0.796 | 0.1646 | -0.0047 [-0.0109, +0.0012] | 0.035 |
| held-out (this run) | 561 | 1.264 | 3.023 | -0.340 [-0.583, -0.140] | 0.782 | 0.1324 | +0.0192 [-0.0003, +0.0367] | 0.134 |

Development source: `docs/evidence/ms4/freeze_20261123/A0/model_card.md`. The held-out guidance errors are smaller than the
development ones (B3's MAE 3.36 against 4.72), so the absolute losses do not compare. Compare the paired differences instead.
- **Value:** the advantage over B3 holds.
- **Probability:** it moved from no better than the base rate to worse than it. This follows the higher fulfilment rate after 2024.

## 8. Preprocessing and resolver checks (protocol section 9)

**Extraction (M4-02.4, rerun 2026-11-24).** The first run (`docs/evidence/ms4/preprocessing/`, 2026-11-20) covered 3 extraction runs
and the sentences of `proc_20261104_r1`. The frozen label run rests on 5 runs and `proc_20261122_r1`, so the check was rerun on those
inputs, as the plan row says (`docs/evidence/ms4/preprocessing_labels_r2/`). It reads extraction records, sentences and run logs only,
and no label row.

| Period | Filings with records | Records | Schema ok | Provenance ok | Quote grounded | Verifier: kept / fixed / added |
|---|---|---|---|---|---|---|
| development (t0 before 2025) | 18,946 | 186,133 | 186,133 | 186,133 | 186,132 | 161,901 / 4,561 / 19,632 |
| held-out period (from 2025) | 3,036 | 30,775 | 30,775 | 30,775 | 30,774 | 27,069 / 735 / 2,969 |

Call counts come from the run logs of all 13 shards, which cover every filing with records. For the held-out period:
- 3,440 filings run, 4,080 chunks, 4,124 extraction and 4,086 verifier call attempts;
- 0 failed filings and 201 rejected propositions.

The two ungrounded quotes, one per period, are listed in `records_not_passing.csv`.

**Resolver.**
- `labels_20261123_r2` was built twice at `84fabe3`, and the second build was byte-identical (`docs/worklog/longtimenos/1123.md`, entry
  "M4-01 re-freeze").
- Its verdict counts by tier, reason and `verdict_source` outside the held-out split are in its `manifest.json`. That file leaves the
  held-out verdict counts empty on purpose.
- Inside the scored held-out set, the counts are those of section 1: 493 fulfilled, 60 not fulfilled, 8 withdrawn, and 72 rows
  indeterminate for `target_period_ended_before_t0`.
- No accuracy figure exists for extraction or verdicts (team decision 2026-11-12: no human checks).

## 9. Disclosures (protocol section 11)

- Not investment advice. A miss is not an accusation of bad faith.
- Held-out claims and their verdicts are public in the app (ADR-0025), and their predictions were withheld until this evaluation.
- A1, B2 and gpt-oss-120b were scored on held-out claims before this protocol (section 2).
- LLM eligibility rests on the provider's documented pretraining cutoff only, so knowledge of later outcomes cannot be ruled out
  (ADR-0013).
- Extraction and verdicts are reported by automated checks only.

## 10. Commands and provenance

```
uv run --project src/eval python -m src.eval.heldout check --protocol src/eval/config/ms4_heldout.yaml          # ready: true
uv run --project src/eval python -m src.eval.heldout run --protocol src/eval/config/ms4_heldout.yaml --candidate a0 \
    --candidate-dir ingest_outputs/scratch/heldout_freeze/a0 --labels ingest_outputs/labels/labels_20261123_r2/labels.parquet \
    --out docs/evidence/ms4/heldout/a0/
python3 docs/evidence/ms4/heldout/tables.py                                     # the tables of sections 3-6 from the run record
uv run --project src/eval python -m src.eval.preprocessing --records 'ingest_outputs/extractions_gcs/ext_doc_v1*/*.records.jsonl' \
    --sentences ingest_outputs/processed_local/proc_20261122_r1/sentences.parquet \
    --run-logs 'ingest_outputs/extractions_gcs_runlogs/ext_doc_v1*/shard_*/*.json' --out docs/evidence/ms4/preprocessing_labels_r2
```

| Item | Value |
|---|---|
| protocol | `ms4_heldout_v1`, YAML sha256 `81ac967b...`, document sha256 `50deb999...`, committed at `c47cd38` (2026-11-24 13:55 ET) |
| frozen code | `bba1dea` (`src/eval`, `src/predict`, `src/resolve/split.py`); evaluated commit `217d52e` (no change to those paths) |
| labels | `labels_20261123_r2`, sha256 `13661d96...` (`label_store_v5`, `resolve_v5`, `proc_20261122_r1`) |
| A0 | `m401_A0_frozen_20261123_r1` (`gs://claimledger/models/m401_A0_frozen_20261123_r1/`), 580 artifacts with the sha256 of the YAML file, 557 LLM responses in `llm/` |
| outputs | `claims.parquet` sha256 `2512a38f...`, `excluded.parquet` sha256 `939cab56...`; `run.json` byte-identical to the ledger's `attempt_1.result.json` (sha256 `52a8506f...`) |
| access log | 3 lines before, 4 after; line 4 at 2026-11-25 02:04:39 UTC |

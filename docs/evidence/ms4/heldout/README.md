# M4-02 held-out run records (`ms4_heldout_v1`)

One directory per candidate, written by `python -m src.eval.heldout run ... --out docs/evidence/ms4/heldout/<candidate>/` (protocol
`docs/experiments/ms4-heldout-protocol.md`, section 7). Report: `docs/experiments/ms4-heldout.md`. Work log:
`docs/worklog/juyuanjuyuan/1124.md`, entry "M4-02 held-out runs".

| Path | What |
|---|---|
| `a0/run.json` | A0's attempt 1 (2026-11-25 02:04 UTC, `ok`): protocol and code state, label and artifact sha256, access-log lines, counts, every metric. Byte-identical to `gs://claimledger/runs/heldout/ms4_heldout_v1/a0/attempt_1.result.json` (sha256 `52a8506f...`); the input paths in `preflight` are the operator's local absolute paths, kept so the two stay identical |
| `a0/claims.parquet` | the 561 modelled held-out claims: identity, t0, verdict, realized value, bounds, threshold, A0's q0.10 / q0.50 / q0.90 and p, B2's p, B4's prediction, the LLM's p and value. No I/B/E/S or price data. M4-04 joins `candidate_p` to returns (its section 10 rules) |
| `a0/excluded.parquet` | the 1 scored claim that could not be built, with its reason |
| `b2/run.json` | `b2`'s attempt 1 (2026-11-26 05:26-06:19 UTC, `ok`, longtimenos' machine; PR #234): B2 and B2p against B0 at t0, 90, 30 and 7 days, with the Murphy decomposition, ECE, reliability tables and breakdowns. Byte-identical to the ledger's `b2/attempt_1.result.json`, as checked by longtimenos (`docs/worklog/longtimenos/1126.md`) |
| `analyst/run.json` | `analyst`'s attempt 1 (2026-11-26 14:45-15:34 UTC, `ok`, same machine): ADR-0041 item 4, B2 and B2p against the consensus-only model on the snapshots with a consensus. Brier scores and differences only (ADR-0041) |
| `b2/snapshots.parquet`, `analyst/snapshots.parquet` | the same file for both (sha256 `e47c0373...`): the 2,100 snapshots of the 559 group B claims, with claim fields, outcome, and the probabilities of B2, B2p, B0 and the base rate by kind. No I/B/E/S value, no price, and no probability of the consensus-only model |
| `b2/excluded.parquet`, `analyst/excluded.parquet` | the 3 claims group B could not build: 1 `implausible_level` (as A0), 2 `no_release_date` |
| `tables.py` | prints every table of the report (sections 3-8) from the `run.json` files here, plus B2 and B2p on development from `../predictor/m401r2_20261123/groupb_metrics.json`; reads no held-out row and computes no new metric |

Use: the final evaluation only. These rows are held-out claims: they are never used for features, model or hyperparameter selection,
prompts, few-shot examples or error analysis that feeds back into a model (AGENTS.md section 5).

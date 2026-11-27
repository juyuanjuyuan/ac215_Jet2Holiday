# M4-02 held-out run records (`ms4_heldout_v1`)

One directory per candidate, written by `python -m src.eval.heldout run ... --out docs/evidence/ms4/heldout/<candidate>/` (protocol
`docs/experiments/ms4-heldout-protocol.md`, section 7). Report: `docs/experiments/ms4-heldout.md`. Work log:
`docs/worklog/juyuanjuyuan/1124.md`, entry "M4-02 held-out runs".

| Path | What |
|---|---|
| `a0/run.json` | A0's attempt 1 (2026-11-25 02:04 UTC, `ok`): protocol and code state, label and artifact sha256, access-log lines, counts, every metric. Byte-identical to `gs://claimledger/runs/heldout/ms4_heldout_v1/a0/attempt_1.result.json` (sha256 `52a8506f...`); the input paths in `preflight` are the operator's local absolute paths, kept so the two stay identical |
| `a0/claims.parquet` | the 561 modelled held-out claims: identity, t0, verdict, realized value, bounds, threshold, A0's q0.10 / q0.50 / q0.90 and p, B2's p, B4's prediction, the LLM's p and value. No I/B/E/S or price data. M4-04 joins `candidate_p` to returns (its section 10 rules) |
| `a0/excluded.parquet` | the 1 scored claim that could not be built, with its reason |
| `tables.py` | prints the tables of the report from the `run.json` files here; reads no held-out row |
| `b2/`, `analyst/` | not yet: run on longtimenos' machine (I/B/E/S, CRSP) with the commands of `../heldout_freeze/README.md` |

Use: the final evaluation only. These rows are held-out claims: they are never used for features, model or hyperparameter selection,
prompts, few-shot examples or error analysis that feeds back into a model (AGENTS.md section 5).

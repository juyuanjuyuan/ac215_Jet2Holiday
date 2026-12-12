# src/explain: LLM + RAG explanation of every served probability (M4-10)

Plan: [`docs/plans/milestone4/10-probability-explanation-rag.md`](../../docs/plans/milestone4/10-probability-explanation-rag.md).
Scope: ADR-0008 (standard goal). The object served is contract 1.4.0's `Explanation` (ADR-0048, `docs/api/openapi.yaml`).

For every claim the API shows a probability for, this stage writes one cached explanation. The text is written by an LLM from
point-in-time inputs. Everything else in the object is copied by code:
- the probability, its source and its interval;
- the threshold;
- the drivers;
- the track record;
- the citations;
- the caveats, the notice and the versions.

A text is shipped only if every validator passes. Otherwise it is regenerated once, and then the deterministic template is used. No
weights are trained (ADR-0005).

## Decisions (D19, ADR-0049, taken up by the owner on 2026-11-30)

| Item | Choice | Why |
|---|---|---|
| Retrieval | BM25 in process (`index.py`), per company, over the processed run's `sentences.parquet` | no embedding model or new cloud resource; deterministic; rebuilt from versioned inputs |
| Drivers | occlusion on the frozen B2p (`drivers.py`): a group of inputs set to the context's typical values, then the change in p | B2p is TabPFN, which has no built-in attribution and no tree member |
| Generator | the cascade: `claude-sonnet-5-5`, then `claude-opus-5-5` when Sonnet's text fails a validator (prompt v2) | picked by a bake-off on development and live B2p claims (`run.py bakeoff/arms/judge/report`), by a rule written in the config before the run, among Sonnet alone, Opus alone, Sonnet draft + Opus edit and the cascade; it also beats the template and the LLM without retrieval on faithfulness (`docs/experiments/ms4-explanations.md`) |
| Scope | every claim with a shown probability: B2p dynamic (live claims) and the development base rate | held-out claims show no probability, so they get no explanation |

## Inputs and point in time

| Input | Where it comes from | Point-in-time rule |
|---|---|---|
| probability, source, threshold, notice | the API's own functions on a serving bundle built **without** held-out claims (`facts.py`) | as served (`as_of`) |
| track record | `facts.py`: scored development claims of the same metric family and horizon whose outcome (`resolved_at`) was public before `as_of`; company and other companies | before `as_of` |
| passages | `index.py`: the company's sentences from filings accepted on a day before `t0`, or from the claim's own filing; never the claim's sentence | filtered before ranking; term statistics from the filtered set only |
| drivers | `drivers.py` on the snapshot `serve.py dynamic --snapshots-out` wrote; the refitted bundle must reproduce the served p within 0.02 (TabPFN's p moves with the predict batch size and the platform) | the snapshot's own features |

The model never sees the claim's verdict. No licensed market data is read.

## Run

```bash
# 1. the serving bundle without held-out claims (read-only on GCS)
INCLUDE_HELDOUT=0 LABEL_RUN=labels_20261126_r5 SERVING_RUN=serving_20261126_r2 SERVING_MANIFEST_SHA256=<data_versions serving hash> \
    deploy/cloudrun/deploy.sh bundle
# 2. facts (API environment)
BUNDLE_DIR=out/api_bundle uv run --project src/api python -m src.explain.facts --out ingest_outputs/explain_local/facts/facts.jsonl
# 3. B2p snapshots, then drivers (predict environment)
uv run --project src/predict --group research --frozen python -m src.predict.serve dynamic ... --as-of <serving as_of> \
    --snapshots-out ingest_outputs/explain_local/snapshots.parquet
uv run --project src/predict --group research --frozen python -m src.explain.drivers --bundle <B2p bundle> \
    --snapshots ingest_outputs/explain_local/snapshots.parquet --out ingest_outputs/explain_local/drivers.parquet
# 4. retrieval, drivers, bake-off, batch (explain environment)
R=ingest_outputs/explain_local/<run_id>
uv run --project src/explain python -m src.explain.run retrieve --run-dir $R --facts .../facts.jsonl --processed-dir <processed run>
uv run --project src/explain python -m src.explain.run attach --run-dir $R --drivers .../drivers.parquet --dynamic <serving>/predictions_dynamic.parquet
uv run --project src/explain python -m src.explain.run bakeoff --run-dir $R     # [SIDE EFFECT] LLM calls
uv run --project src/explain python -m src.explain.run arms --run-dir $R        # [SIDE EFFECT] LLM calls (the arm without retrieval)
uv run --project src/explain python -m src.explain.run judge --run-dir $R       # [SIDE EFFECT] LLM calls
uv run --project src/explain python -m src.explain.run report --run-dir $R
uv run --project src/explain python -m src.explain.run batch --run-dir $R --strategy <picked>   # [SIDE EFFECT] LLM calls; resumable
uv run --project src/explain python -m src.explain.run check --run-dir $R
```

After a new label or serving run, `seed` carries over the explanations that still hold (probability and threshold unchanged, an LLM
text still passes every validator on the new inputs), so `batch` writes only the rest:
`run.py seed --run-dir $R --seed-from <earlier run>/explanations.jsonl` after `retrieve` and `attach`. The whole refresh (fetch, compute,
publish, GKE redeploy) is `scripts/explain_refresh.sh`; runbook `docs/runbooks/explain-refresh.md`.

The drivers step runs TabPFN on CPU: about an hour for 327 snapshots (one predict call of all occluded copies). Start it with `nohup`
so it outlives the shell; it writes its output before it checks the gap, so a failed check keeps the work.

The LLM runs as `claude -p` in an empty directory, as `src/resolve`'s readers do. A usage limit stops `bakeoff`, `judge` or `batch`
with exit 2. Rerun the same command after the limit resets: done claims are kept.

## Output for the API (M4-05.9 reads it)

`run.py batch` writes `explanations.jsonl` in the run directory, one line per claim:

| field | meaning |
|---|---|
| `claim_id` | the API's claim id (`proposition_id`) |
| `as_of` | the as-of date of the probability explained |
| `explanation` | the `Explanation` object of contract 1.4.0 (`schema/explanation.schema.json`), `kind` `llm` or `template` |
| `first_pass`, `llm_shipped`, `fails`, `models`, `seconds`, `tokens` | the run's record (not served) |

How the API should use it:
- Serve a cached explanation only when `explanation.probability` (`p_fulfilled`, `interval`, `source`, `as_of`) equals the probability
  the API shows now (`_shown_probability`). After a new serving run or label run, the old cache no longer matches, and the API falls back
  to its own template until the explanations are regenerated.
- `explanation.versions` names the strategy, the prompt, the LLM, the index and the predictor.
- The numbers in the object were copied from a serving bundle built without held-out claims, so they equal what the API serves for the
  same label and serving run.
- `run.py check` verifies before publishing that every line validates against the schema and that its numbers equal the facts.

## Current output

Run `explain_20261211_r1` (`scripts/explain_refresh.sh`, 2026-12-12), configuration `explain_v2.yaml`, strategy cascade:
- 16,460 explanations, one per claim with a shown probability for `labels_20261209_r1` / `serving_20261209_r1`, held-out claims excluded
  (15,857 base rate, 603 B2p dynamic);
- all 16,460 written by an LLM (16,239 on the first pass), 0 template;
- `run.py check`: 0 errors.

Results and every variant tried (on the M4-10 run): `docs/experiments/ms4-explanations.md`. Evidence: `docs/evidence/ms4/explain/`,
`docs/evidence/ms5/gke/explanations_labels_20261209_r1_explain_20261211_r1.md` (what the deployed API serves).
Published create-only to `gs://claimledger/explanations/explain_20261211_r1/`: `explanations.jsonl` (sha256 `f4c6ee36…`), `check.json`,
`inputs.json`, `seed.json`, `explanations.sha256`. A rerun publishes under a new run id.

## Validators (`validate.py`)

| Check | What fails it |
|---|---|
| `numbers` | a number that no input holds. Allowed are the inputs' values at their usual scales, the numbers in the cited sentences, and counts 0-10 |
| `citations` | a marker `[P<n>]` that names no retrieved passage |
| `after_as_of` | a year after the as-of year (unless the target period names it); hindsight phrasing ("turned out", "later reported", ...) |
| `advice` | buy, sell or hold language; price targets; "investors should" |
| `bad_faith` | lie, mislead, fraud, manipulate, ... |
| `length` | empty, or more than 160 words |

## Files

`schema.py` and `schema/explanation.schema.json` (contract 1.4.0's `Explanation`; a test keeps them equal), `facts.py`, `index.py`,
`drivers.py`, `template.py`, `validate.py`, `generate.py`, `run.py`, `config/explain_v1.yaml` and `config/explain_v2.yaml` (shipped), `prompts/`.

Tests: `uv run --project src/explain pytest tests/explain -q` (offline, with a fake LLM client and a fixture corpus).

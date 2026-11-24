# Held-out scorer rehearsal on A0's real artifacts (2026-11-20, no held-out read)

Evidence for PR #178 (M4-02.6/.7/.8), entry `docs/worklog/juyuanjuyuan/1120.md`. Nothing here reads a held-out row:
`ingest_outputs/heldout_access.jsonl` had 2 lines before and after every step.

Inputs: A0 = `gs://claimledger/models/m304_v0_base_20261108_r1/` (M3-04, code commit 74b0a9b), its label run `labels_20261106_r1`,
processed run `proc_20261104_r1` (the four tables at the sha256 in A0's `run.json`) and the 11 extraction record files it lists.

## 1. A0 reproduces byte for byte

`rolling.parquet` (the per-claim development predictions) is not in the bucket, so A0 was rerun at its own commit in a scratch
worktree on the same inputs:

```bash
git worktree add --detach <scratch>/wt_a0 74b0a9b
cd <scratch>/wt_a0
uv run --project src/predict --frozen --with scikit-learn==1.9.1 python -m src.predict.predictor \
  --labels <repo>/ingest_outputs/labels/labels_20261106_r1/labels.parquet \
  --processed-dir <repo>/ingest_outputs/processed_gcs/proc_20261104_r1 \
  --records "<repo>/ingest_outputs/extractions_gcs/ext_doc_v1/shard_*.records.jsonl" \
            "<repo>/ingest_outputs/extractions_gcs/ext_doc_v1_d25/shard_*.records.jsonl" \
            "<repo>/ingest_outputs/extractions_gcs/ext_doc_v1_d25b/shard_*.records.jsonl" \
  --out <scratch>/a0_rerun/m304_v0_base_20261108_r1
```

`metrics.json`, the 19 quantile models, `prep.json`, `config.json`, `calibration.json` and `predictions.parquet` (23 files) are
byte-identical to the bucket's. Caveat: the `src/predict` lockfile at 74b0a9b does not declare scikit-learn, which LightGBM's sklearn
interface needs (declared later in 9916c1f), so the rerun adds `--with scikit-learn==1.9.1`, the version locked today.

## 2. `src/eval/scoring.py` gives A0's development metrics

[`compare_a0.py`](compare_a0.py) scores the rerun's `rolling.parquet` (2,501 development claims, folds 2019-2024) with
`scoring.evaluate` and B1-B3 as M3-04 defines them, and compares each value with `metrics.json`:

```bash
PYTHONPATH=. uv run --project src/eval --frozen python docs/evidence/ms4/heldout_rehearsal/compare_a0.py \
  <scratch>/a0_rerun/m304_v0_base_20261108_r1 <scratch>/a0/m304_v0_base_20261108_r1/metrics.json <scratch>/compare_a0.json
```

**132 of 132 values equal** ([`compare_a0.json`](compare_a0.json)):
- the cells: pooled, six years, two claim kinds, two company groups (A0 reports both groups unweighted, so they are compared with
  unweighted cells);
- the values: n, companies, share fulfilled, pinball, MAE, B3 MAE, 80% coverage and width, Brier of the model, B1 and B2;
- the company-clustered 95% intervals of MAE minus B3 and Brier minus B2 (1,000 draws, seed 20261104).

Pooled values that `metrics.json` does not have:

| metric | value [95% interval] |
|---|---|
| ECE | 0.0323 [0.0190, 0.0601] |
| Murphy reliability | 0.0028 |
| Murphy resolution | 0.0054 |
| Murphy uncertainty | 0.1614 |
| RMSE | 8.2299 |

## 3. `heldout preflight` on a candidate directory built from A0

[`preflight_a0.py`](preflight_a0.py) builds a candidate directory of 197 files:
- `model/` and `run.json` of A0;
- `llm/`, the 174 ADR-0015 gpt-oss-120b responses of `docs/evidence/ms2/llm_heldout/`.

It writes a protocol copy that pins these files and A0's label run (gitignored `ingest_outputs/scratch/heldout_rehearsal/`), then runs
`python -m src.eval.heldout preflight` five times. Output: [`preflight_a0.json`](preflight_a0.json).

| case | result |
|---|---|
| the real candidate | exit 0. Model, processed tables and records verified at their sha256; 3,926 development claims; B2 = 0.807438; 174 LLM responses, 172 valid, one prompt hash |
| another label file than the protocol pins | exit 2, refused |
| the protocol pins a label run the model was not trained on | exit 2, refused (`run.json` label sha256) |
| a model file changed after pinning | exit 2, refused |
| an unpinned extra file in `model/` | exit 2, refused |

Found and fixed: the second and fourth refusals first ended in a traceback with exit 1. Under `python -m`, `__main__` and
`src.eval.heldout` were two module objects, and the scorer raised the other module's `Refused`. Nothing was reserved or read either
way. `heldout.py` now runs the package module's `main`; `tests/eval/test_candidates.py::test_python_m_reports_a_scorer_refusal_as_refused`
fails on the old code and passes on the new.

## Not shown here

A0 was trained on `labels_20261106_r1`. The frozen candidates must be trained on the label run the protocol freezes (D-1), or
`preflight` refuses them, as case 3 shows.

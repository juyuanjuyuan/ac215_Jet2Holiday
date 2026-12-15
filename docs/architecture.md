# Architecture map

A map of the pipeline and where each piece lives. It indexes contracts; it does not replace them. The application design document
[`design/application-design.md`](design/application-design.md) (M4-08) describes the components, the data flow with its run ids, the
API and the code organization in full. The detailed design is in `docs/requirements/`, updated in scope by accepted [ADR-0005](decisions/ADR-0005-single-outcome-task.md). Outcome prediction is the only learned task; extraction is pretrained LLM few-shot inference at document level, with LLM-drafted, human-reviewed examples and a second LLM call that verifies each chunk ([ADR-0006](decisions/ADR-0006-document-context-extraction-rules.md)); nobody verifies the run output ([ADR-0010](decisions/ADR-0010-human-verification-of-llm-extraction.md) rejected 2026-10-17). Goals added 2026-10-15 ([ADR-0008](decisions/ADR-0008-explanation-and-recommendation-goals.md), accepted 2026-11-12 for the goal structure):
- **Standard goal:** a pretrained LLM with point-in-time retrieval explains each served probability. It has no learned weights (M4-10).
- **Ultimate goal (stretch):** a fine-tuned recommendation LLM, outside ADR-0005's scope (M5-09, gated by D20-D22).

Stage directories marked *proposed* (`src/explain`, `src/recommend`) do not exist yet; create them with the same shape as `src/process/`.

Macro acquisition (2026-10-15): 22 selected first-tier indicators fetched from original agencies and published as `macro_20261015_r1` ([ADR-0009](decisions/ADR-0009-first-tier-macro-acquisition.md), [coverage/evidence](macro-data.md)). Exact responses and manifest are under `raw/macro/`; code-generated Treasury 5Y breakeven is under `processed/macro_20261015_r1/macro/`. Historical vintages are incomplete. Release-date alignment remains required; revised-vintage feature policy is **TBD** (D23), with no current model input/schema changes.

```mermaid
flowchart LR
  A["EDGAR filings<br/>src/ingest"] --> B["raw/ (GCS, write-once)"]
  B --> AU["audit tables + expected counts<br/>src/audit (independent of process)"]
  AU -.-> C
  B --> C["processed/ text, sentences, XBRL periods<br/>src/process"]
  C --> E["LLM few-shot extraction, document level<br/>+ LLM verifier call<br/>src/extract (ext_doc_v1 complete)"]
  C --> F
  E --> F["Resolver: XBRL facts first, then SEC filings (ADR-0032)<br/>src/resolve"]
  F --> G["Label store: resolved claims"]
  G --> H["Outcome predictors, frozen: A0 value + conformal, B2p dynamic,<br/>M4-15 family models; serving tables<br/>src/predict"]
  E --> L["Ordinary LLM outcome baseline<br/>predictions scored against XBRL actuals"]
  E --> H
  C --> H
  G --> I["Track records vs peer base rate"]
  H --> J["API (contract 1.2.0, Cloud Run) and ledger UI<br/>src/api, src/frontend (React screens: M4-06)"]
  G --> V["Held-out evaluation of the frozen candidates<br/>src/eval (M4-02)"]
  H --> V
  I --> J
  H --> X["LLM + RAG explanation of each probability<br/>point-in-time retrieval, cited; no learned weights<br/>src/explain (proposed, M4-10)"]
  C --> X
  G --> X
  X --> J
  H -.-> R["Stretch: fine-tuned recommendation LLM<br/>probability + stock data up to t0 + macro at t0<br/>src/recommend (proposed, M5-09; not shown as advice)"]
```

Resolved claims contain later first-reported XBRL realized values and derived verdicts. Actual numerical values (or a declared realized-minus-threshold transformation) supply outcome training labels; prior resolved claims also support point-in-time history and track records. LLM-drafted, human-reviewed examples go into the extraction prompt (ADR-0006); nobody verifies the run output (ADR-0010 rejected); LLM outcome responses are predictions, never labels.

## Three layers, three sources of truth

| Layer | Question | Source of truth | Validated by |
|---|---|---|---|
| 1. Resolution | Was this claim fulfilled? | Later-reported XBRL facts first, then the company's SEC filings and other public sources (ADR-0032) | Automated checks: offline rule tests, byte-identical reruns, verdict counts by tier, reason and source (no human audit, team decision 2026-11-12) |
| 2. Prediction | For an open claim, what is the outcome distribution? | Labels from layer 1 | Out-of-sample calibration and conformal coverage |
| 3. Track record | How reliable is this company on metric X over horizon h? | Counting over layer 1 | Bookkeeping, always shown with peer base rates |

## GCS layout (`gs://claimledger/`)

Top-level prefixes (D17, decided in [ADR-0017](decisions/ADR-0017-automated-pipeline-standing-rules.md) C2): every derived layer gets its
own prefix, written by code, create-only. Create-only writes by the pipeline under `raw/`, `processed/`, `extractions/`, `labels/`,
`audit/` (ADR-0019) and `runs/` are approved in advance (ADR-0017 C1); deleting or overwriting stays a person's call. Current contents: `docs/STATUS.md`
"Data layers".

| Prefix | Layer | Producer |
|---|---|---|
| `raw/` | source documents and snapshots (`edgar/`, `edgar-index/` with the 10-K/10-Q filing-index pages since `edgar-v0.5`, `edgar-xbrl/`, `kenfrench/`, `crsp/`, `macro/`), write-once | `src/ingest` |
| `processed/<run_id>/` | processed tables and manifest, a new run id every time | `src/process`; the macro snapshot `src/ingest/ingest_macro.py` |
| `annotations/` | seed candidates and annotation exports, append-only | `src/process` upload (`seed_v0`), annotation tools |
| `extractions/<run_id>/` | extraction records and manifest | `src/extract` |
| `labels/<version>/` | verdicts and the label store | `src/resolve` |
| `audit/<run_id>/` | an audit run's per-filing tables and a copy of its manifest (ADR-0019); the small files stay in git | `src/audit` (`upload`) |
| `runs/` | run reports; `runs/heldout/<protocol_id>/<candidate>/`, the held-out evaluation ledger (create-only) | `src/ingest`; `src/eval` |
| `models/<run_id>/` | predictor runs, create-only: prediction table, model files, metrics, run record, model card, sha256 manifest (first: `m304_v0_base_20261108_r1`, M3-04 v0); the frozen bundles (`m401_A0_frozen_*`, `m401_B2p_frozen_*`, `m415_bundle_*`); the API's prediction tables for open claims (`serving_<date>_rN`, M4-11.5) | `src/predict` (`publish`, `serve.py`) |
| `serving/` | not created: the serving tables are under `models/serving_*`, and `src/api/bundle.py` bakes the serving bundle into the image | - |
| `pilot/` | stale pilot of 5 tickers, not read by any stage; deletion pending the owner | - |

## Contracts (where each interface is documented)

| Interface | Producer | Consumer | Documented in |
|---|---|---|---|
| `raw/` objects and metadata | `src/ingest` | `src/process` | `src/ingest/README.md` |
| Audit tables (the six `AUDIT_FILES` names), `expectations.yaml`, `t0_acceptance.csv`: small files in `ingest_outputs/audit/runs/<run_id>/`, tables in `gs://claimledger/audit/<run_id>/` (ADR-0019) | `src/audit` (ADR-0017 D1) | `src/process` gates A3, D1, D2, D4, D5, D9 (since `process-0.2.0`, ADR-0019 part 2: the passed run whose raw digest equals `process`'s inventory, each table checked against the run's manifest; the committed r2 copies in `ingest_outputs/audit/` are history) | `src/audit/README.md`, ADR-0019 |
| `processed/<run_id>/` tables (`filings`, `sentences`, `fin_periods`, `filing_context`, `dim_company`), manifest | `src/process` | extract, resolve, predict | `src/process/README.md` (`process-0.2.0`: `dim_company` covers the 50 and the 300 of ADR-0020, with `universe_source`, `ff12`, `inclusion_prob`; t0 from the acceptance time, section "Companies (A4)"; `process-0.4.0`: capex columns in `fin_periods`, ADR-0044, section "XBRL (C)") |
| `annotations/` exports | annotation task | seed candidates (`seed_v0`); the reviewed extraction examples `examples_v1` are kept in git (`data/annotation/`), not exported | `docs/annotation/label_set.md`, `docs/annotation/examples.md` |
| Proposition record (metric, direction, target period, comparison base, magnitude with source, tier) | extract | resolve, predict | schema v0 in `src/extract/schema/proposition.schema.json`, validator `src/extract/schema.py`, ADR-0004 (proposed; resolver/predictor review pending, M2-05.2) |
| Verdicts (`fulfilled`, `not_fulfilled`, `withdrawn`, `indeterminate`) and the label store (`labels/<run_id>/labels.parquet`, schema `label_store_v5`: verdict source and evidence, withdrawals, directional columns, outcome date) | resolve | predict, eval, track records, API | `src/resolve/README.md` (sections "Label store" to "Capex rule"), ADR-0034, ADR-0022, ADR-0027, ADR-0042; the split: `src/resolve/split.py` |
| Prediction output: the frozen bundles, and the serving tables for open claims (`predictions.parquet` of A0 with median and 80% interval, `predictions_dynamic.parquet` of B2p, `predictions_families.parquet` of M4-15) | predict | API (`src/api/bundle.py --predictions`, `--dynamic`, `--families`; `--published` reads earlier serving runs' `predictions_dynamic.parquet`, ADR-0051), eval | `src/predict/README.md` (sections "Frozen B2 and B2p", "Serving live claims", "Multi-family predictor"), `docs/runbooks/serving-predictions.md`, ADR-0028, ADR-0041, ADR-0043 |
| Held-out evaluation (the frozen label run's held-out rows, the candidate's artifacts checked by sha256; run record and tables, the ledger under `runs/heldout/`) | eval | the final report | `src/eval/README.md`, `docs/experiments/ms4-predictor-protocol.md` |
| Explanation (text, citations to accession and sentence, drivers, versions; the number copied from the prediction output) | explain | API | not yet written (M4-10.1, `src/explain/schema/explanation.schema.json`; ADR-0008 proposed) |
| API contract v1 (`/v1`: companies, claims, ledger, predict; `data_version` and `model_version` in every response; uniform errors with `request_id`; 1.1.0 adds the M3-04 estimate `prediction.model` / `prediction.outcome`; 1.2.0 adds `dynamic` (B2p) and `family_probability` (M4-15); 1.3.0 `analyst_probability` and `combined_probability` (M4-11.6); 1.4.0 search, peers, calibration, ladder, explanation, verdict source and evidence, tier, directional verdict, typed predict; 1.5.0 `dynamic.published` (ADR-0051); 1.6.0 `dynamic.events`, derived by the API from the served claims and filings (ADR-0052); all additive) | `src/api` (reads the serving tables, `ladder.json` and `calibration.json` through the serving bundle) | frontend (M4-06), the smoke test, teaching staff | `docs/api/openapi.yaml`, ADR-0021 (accepted 2026-11-09), ADR-0048 (1.4.0), ADR-0051 (1.5.0), ADR-0052 (1.6.0), `src/api/README.md`, `docs/api/README.md` (generated examples) |

When you create or change a contract: document it in the producer's README (or a schema file next to it), write an ADR if consumers exist, and update this table.

## Where each stage lands by course milestone

Dates and tasks: the roadmap `docs/plans/README.md` and `docs/plans/milestoneN/` (keep this table in sync with them: AGENTS.md section 9).

| Stage / piece | MS2 (2026-10-20) | MS3 (2026-11-12) | MS4 (2026-12-01) | MS5 (2026-12-11) |
|---|---|---|---|---|
| ingest, process | containers, data versions, sample slice | processed r3 if D6/D7 change it | - | incremental ingest, new run, append-only test |
| annotate | guideline + reviewed prompt examples (`examples_v1`); no human verification (ADR-0010 rejected) | preprocessing quality checks | automated checks of the frozen extraction only (M4-02.4; no human audit) | - |
| extract | document-level few-shot inference with a verifier call (`ext_doc_v1`, complete), schema v0 (ADR-0004, ADR-0006, ADR-0011); no human verification (ADR-0010 rejected) | versioned batch inference + run record with automated checks | freeze prompt/model/schema configuration | cached inference of new accessions only |
| resolve | revenue resolver v0 | tiers, lineage, label store, split and purge | - | rescoring |
| predict | ordinary LLM outcome baseline, no weight fitting by default | trained numerical outcome predictor, conformal | outcome experiments, ablations and held-out evaluation | outcome retrain/gate, prospective evaluation |
| explain (standard goal) | - | optional early start: point-in-time retrieval index | cached LLM + RAG explanations, validators, development audit, served in API v2 (M4-10) | explanations for rescored claims; shown at the booth |
| recommend (ultimate goal, stretch) | - | - | D20 framing (11-17); D21 acquisition approved; D22 fine-tuning (11-24), D23 feature policy TBD | protocol and development baselines (M5-09); fine-tuning and evaluation may continue after the course |
| selection, eval | - | - | held-out evaluation, selection correction, trading test (stretch) | final evaluation on the prospective set |
| api | skeleton | v1 on Cloud Run, logging | v2 contract, tests | on GKE, deploy on merge |
| frontend | static page, wireframes | - | React, five screens | phone-ready key screens, booth |
| MLOps | compose, uv per stage, local Docker | W&B, Vertex job and pipeline | GitHub Actions CI, 50% coverage | GKE, CI/CD, 70% coverage, gates |

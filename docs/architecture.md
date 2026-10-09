# Architecture map

A map of the pipeline and where each piece lives. It indexes contracts; it does not replace them. The detailed design is in
`docs/requirements/`. Stage directories marked *proposed* do not exist yet; create them with the same shape as `src/process/`.

```mermaid
flowchart LR
  A["EDGAR filings<br/>src/ingest"] --> B["raw/ (GCS, write-once)"]
  B --> C["processed/ text, sentences, XBRL periods<br/>src/process"]
  C --> D["FLS span extraction<br/>src/extract (MS2 baselines)"]
  D --> E["Proposition generator, LoRA<br/>src/extract (proposed)"]
  E --> F["Resolver vs XBRL facts<br/>src/resolve (proposed)"]
  F --> G["Label store: resolved claims"]
  G --> H["Outcome predictor + conformal<br/>src/predict (proposed)"]
  E --> H
  G --> I["Track records vs peer base rate"]
  H --> J["API and ledger UI<br/>src/api, frontend (proposed)"]
  I --> J
```

Resolved claims flow two ways: into the track records users see, and back into training data for the predictor.

## Three layers, three sources of truth

| Layer | Question | Source of truth | Validated by |
|---|---|---|---|
| 1. Resolution | Was this claim fulfilled? | Later-reported XBRL facts | Agreement with human audit on a stratified sample |
| 2. Prediction | For an open claim, what is the outcome distribution? | Labels from layer 1 | Out-of-sample calibration and conformal coverage |
| 3. Track record | How reliable is this company on metric X over horizon h? | Counting over layer 1 | Bookkeeping, always shown with peer base rates |

## Contracts (where each interface is documented)

| Interface | Producer | Consumer | Documented in |
|---|---|---|---|
| `raw/` objects and metadata | `src/ingest` | `src/process` | `src/ingest/README.md` |
| `processed/<run_id>/` tables (`filings`, `sentences`, `fin_periods`, `filing_context`, `dim_company`), manifest | `src/process` | extract, resolve, predict | `src/process/README.md` |
| `annotations/` exports | annotation task | extract training, evaluation | not yet written (annotator owns it) |
| Proposition record (metric, direction, target period, comparison base, magnitude with source, tier) | extract | resolve, predict | `src/extract/schema/proposition.schema.json` (v0) and ADR-0004 (proposed 2026-10-09); `src/extract/README.md` |
| Verdicts (`fulfilled`, `not_fulfilled`, `withdrawn`, `indeterminate`) and the label store | resolve | predict, track records, API | not yet written (resolve owner) |
| Prediction output (conformal interval, implied probability, "insufficient support") | predict | API | not yet written (predict owner) |

When you create or change a contract: document it in the producer's README (or a schema file next to it), write an ADR if consumers exist, and update this table.

## Where each stage lands by course milestone

Dates and tasks: the roadmap `docs/plans/README.md` and `docs/plans/milestoneN/` (keep this table in sync with them: AGENTS.md section 9).

| Stage / piece | MS2 (2026-10-20) | MS3 (2026-11-12) | MS4 (2026-12-01) | MS5 (2026-12-11) |
|---|---|---|---|---|
| ingest, process | containers, data versions, sample slice | processed r3 if D6/D7 change it | - | incremental ingest, new run, append-only test |
| annotate | seed labels, kappa | - | held-out gold sample after freeze | - |
| extract | baselines, proposition schema v0 | LoRA runs vs baselines, batch extraction | full grid, ablations, frozen candidate | extraction of new filings only |
| resolve | revenue resolver v0 | tiers, lineage, label store, split and purge | - | rescoring |
| predict | - | predictor v0 and conformal | text-aware variant (stretch) | retrain and promotion gate |
| selection, eval | - | - | held-out evaluation, selection correction, trading test (stretch) | final evaluation on the prospective set |
| api | skeleton | v1 on Cloud Run, logging | v2 contract, tests | on GKE, deploy on merge |
| frontend | static page, wireframes | - | React, five screens | phone-ready key screens, booth |
| MLOps | compose, uv per stage, local Docker | W&B, Vertex job and pipeline | GitHub Actions CI, 50% coverage | GKE, CI/CD, 70% coverage, gates |

## GCS layout (`gs://claimledger/`)

`raw/` (write-once), `processed/<run_id>/` (code-generated, create-only, new run id per publish), `annotations/` (append-only), `runs/` (run reports). Details and write rules: `skills/2-data-stage.md`, `src/ingest/README.md`.

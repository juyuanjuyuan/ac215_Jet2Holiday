# Architecture map

A map of the pipeline and where each piece lives. It indexes contracts; it does not replace them. The detailed design is in
`docs/requirements/`. Stage directories marked *proposed* do not exist yet; create them with the same shape as `src/process/`.

```mermaid
flowchart LR
  A["EDGAR filings<br/>src/ingest"] --> B["raw/ (GCS, write-once)"]
  B --> C["processed/ text, sentences, XBRL periods<br/>src/process"]
  C --> D["FLS span extraction<br/>src/extract (proposed)"]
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
| Proposition record (metric, direction, target period, comparison base, magnitude with source, tier) | extract | resolve, predict | example record in the detailed proposal; freeze it as an ADR plus a schema file when extract starts |
| Verdicts (`fulfilled`, `not_fulfilled`, `withdrawn`, `indeterminate`) and the label store | resolve | predict, track records, API | not yet written (resolve owner) |
| Prediction output (conformal interval, implied probability, "insufficient support") | predict | API | not yet written (predict owner) |

When you create or change a contract: document it in the producer's README (or a schema file next to it), write an ADR if consumers exist, and update this table.

## GCS layout (`gs://claimledger/`)

`raw/` (write-once), `processed/<run_id>/` (code-generated, create-only, new run id per publish), `annotations/` (append-only), `runs/` (run reports). Details and write rules: `skills/2-data-stage.md`, `src/ingest/README.md`.

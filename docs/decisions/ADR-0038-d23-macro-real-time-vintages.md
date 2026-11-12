# ADR-0038: D23, macro features from the Philadelphia Fed real-time data set, using the vintage known at t0

- Status: accepted 2026-11-12
- Date: 2026-11-12
- Raised by: the roadmap register, D23 (deferred on 2026-10-15, ADR-0009); the M3-04 variant `base+macro`
  (`docs/experiments/ms3-predictor.md`)
- Decided by: the team, 2026-11-12, relayed by longtimenos (`docs/worklog/longtimenos/1112.md`). Adding a data source is a
  decision under AGENTS.md section 6, item 1.
- Related: ADR-0009 (the 22 original-provider indicators; vintage policy deferred); ADR-0028 (the predictor); M4-01, M4-11, M5-09

## Context
- **The question.** D23 asked how revised macro data becomes predictor columns.
- **Existing rules.** ADR-0009 requires alignment by release date and forbids backfilling a later revision to t0. It also records
  that the team prefers the revised macro state.
- **The variant.** The M3-04 research variant `base+macro` adds 9 features from the Federal Reserve Bank of Philadelphia's
  Real-Time Data Set for Macroeconomists (RTDSM).
  - The source has one column per vintage, so the value known on any date can be read.
  - It is outside the 22 indicators of ADR-0009.
- **Results.** On the development folds, `base+macro` against `base` (`docs/experiments/ms3-predictor.md`):

  | Metric | `base+macro` | `base` |
  |---|---|---|
  | MAE | 4.278 | 4.377 |
  | 80 % coverage | 0.795 | 0.801 |
  | Brier score | 0.1613 | 0.1591 |
  | ECE | 0.053 | 0.032 |

## Options
1. Use the latest vintage released by the prediction date, so revisions known by then are included.
2. Use first-release values only.
3. Keep D23 open and use no macro features.

## Decision
**Option 1, with the RTDSM approved as a source.**
1. **Source.** The RTDSM series ROUTPUT, RINVBF, RCONM, PCONX, EMPLOY, RUC, PCPI, PCPIX and IPT. The files and transforms are in
   `MACRO_FILES` in `src/predict/features.py`.
2. **Rule.** A claim's features use the latest vintage that is available at the claim's t0.
   - Availability is taken conservatively by `features.vintage_available`, for example ROUTPUT26M11 -> 2026-12-01 and
     RUC26Q3 -> 2026-10-01.
   - No later revision is backfilled.
3. **Use.** Predictor features (M4-01, M4-11) and the inputs of M5-09. M4-01 decides whether a macro variant is a candidate, and
   reports every variant.
4. **Provenance.** The files used so far are a local download, retrieved 2026-11-04T16:32:04Z (`ingest_outputs/macro_rt/`), and
   are not in the bucket.
   - Before a published or served model uses them, the snapshot is stored create-only under `raw/`.
   - Its manifest records the source URL, the retrieval time and the sha256.

## Consequences
- **Stale "D23 is open" notes are answered here:** the comment in `features.py` and the `base+macro` line of
  `src/predict/README.md`. The comment is updated with the next change to the predict code.
- **Served variant:** `base` stays the served variant until M4-01 freezes a candidate.
- **Calibration:** `base+macro` has a worse ECE than `base`, so M4-01 reports both.

## Rollback plan
Drop the macro columns, which leaves variant `base`. No data has to be deleted.

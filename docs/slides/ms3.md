# MS3 presentation outline (M3-06.6)

15 minutes, then Q&A. Scope: only what the team did between the MS2 submission (2026-10-20) and MS4; MS2 work appears only as the
starting point on slide 1. Two slides per member on their own MS3 work; slide 11 is a 30-second close.
Plan: [`docs/plans/milestone3/06-delivery-and-presentation.md`](../plans/milestone3/06-delivery-and-presentation.md) (M3-06.6). Evidence:
[`docs/evidence/ms3/README.md`](../evidence/ms3/README.md). Every number below is from the file named under its slide.

Every member answers on every part (C3.10): the Q&A bank is M3-06.7.

## Running order

| # | Slide | Speaker | Time | Clock |
|---|---|---|---|---|
| 0 | Title | paranxia919 | 0:15 | 0:15 |
| 1 | From MS2 to MS3: what changed | paranxia919 | 1:15 | 1:30 |
| 2 | The data change: 50 -> 350 companies (D25) | juyuanjuyuan | 1:30 | 3:00 |
| 3 | Extraction at 350-company scale | paranxia919 | 1:15 | 4:15 |
| 4 | Resolver v1 and the label store | ewu18 | 1:15 | 5:30 |
| 5 | What the labels show: tiers and the second metric | ewu18 | 1:15 | 6:45 |
| 6 | Predictor v0: target, model, uncertainty | longtimenos | 1:15 | 8:00 |
| 7 | Results against the baselines | longtimenos | 1:30 | 9:30 |
| 8 | Tracking and serverless training | emilyyyliuu | 1:15 | 10:45 |
| 9 | The Vertex AI pipeline | emilyyyliuu | 1:15 | 12:00 |
| 10 | API on Cloud Run, monitoring, live demo | juyuanjuyuan | 2:15 | 14:15 |
| 11 | Gaps and MS4 | paranxia919 | 0:30 | 14:45 |

The order follows the data: universe -> extraction -> labels -> model -> training in the cloud -> serving.

## Slides

### 0. Title (paranxia919)
Claim Ledger: do companies do what their filings say they will? Team handles, MS3, 2026-11-12. Footer on every slide: *Not investment
advice. A missed claim is not an accusation of bad faith.*

### 1. From MS2 to MS3: what changed (paranxia919)
- **Message:** MS3 turned a 50-company prototype into a cloud system with a trained model.
- MS2 ended with: 50 companies, LLM extraction, resolver v0 verdicts, baselines only, API and page in local Docker.
- MS3 added: 350 companies; a label store with one shared split; predictor v0 with intervals; W&B, a Vertex job and a pipeline; a
  public API on Cloud Run with logging.
- **Figure:** the architecture with the MS3 pieces highlighted: SEC EDGAR -> ingest (`raw/`) -> process -> extract -> resolve (label store)
  -> predict (Vertex pipeline, W&B) -> `models/` -> API (Cloud Run) -> Cloud Logging, all around the GCS bucket.
- Source: root `README.md`, "What changed since Milestone 2".

### 2. The data change: 50 -> 350 companies (juyuanjuyuan)
Not a task in the MS3 plans: the team decided it on 2026-10-29 (ADR-0020), after the plans were written.
- **Message:** the 50 largest companies almost always meet their guidance, so there was little to learn from; we widened the universe by a
  rule fixed before looking at any claim.
- **Why:** among the 50, 88.8 % of development claims and 168 of 174 held-out claims were met (raised by ewu18 as D25).
- **Rule** (longtimenos, PR #77): as of 2015-12-31, US common stock on NYSE, Nasdaq or NYSE American, market cap >= USD 100M, delisted
  companies and financials kept; places per Fama-French industry in proportion to market cap; a random sample within each industry
  (fixed seed); every company has an exact inclusion probability, so the 300 stand for 2,864 eligible companies. Keyed by CIK; two CIKs
  corrected after the draw (ADR-0020 amendment).
- **What it took:** ingest of all 350 (48,871 SEC requests, 0 failures, 37,883 raw objects); `process` part 2 (t0 from SEC acceptance
  time, industry and inclusion probability per company); processed run `proc_20261104_r1` with 339 companies (11 held until D7).
- **Payoff:** 1,784 of the predictor's 2,501 test claims come from the added 300 (717 from the 50).
- **Figure:** 50 vs 350 companies and test claims, side by side.
- Source: `docs/decisions/ADR-0020-d25-add-300-companies.md`, `docs/STATUS.md` (ingest and process rows), `docs/experiments/ms3-predictor.md`.

### 3. Extraction at 350-company scale (paranxia919)
- **Message:** the same frozen extractor now covers about six times the filings of MS2 (23,974 vs 4,040), so every label comes from one configuration.
- No prompt or model change since MS2 (`ext_doc_v1`: model, prompts, examples, verifier frozen; ADR-0017 standing rules).
- Three runs: `ext_doc_v1` (the 50, 4,040 filings) + `ext_doc_v1_d25` (the 300, 17,074 filings, five shards, one per member) +
  `ext_doc_v1_d25b` (41 companies a later processed run brought back, 2,860 filings) = **210,835 records**.
- Quality: automated checks (schema validity, quote grounding, verifier counts); MS2 output reviewed by team members, review not yet
  documented (ADR-0016). An independent quality set is moved to MS4.
- **Figure:** filings and records per run (stacked bar).
- Source: `src/extract/README.md` "MS3 runs and handoff", `docs/plans/milestone3/02-llm-batch-extraction.md`.

### 4. Resolver v1 and the label store (ewu18)
- **Message:** one label store is the single source of truth for training, evaluation and the API.
- `labels_20261106_r1`: 210,835 rows, 339 companies; one row per extracted proposition with its verdict, t0 and split.
- Split by issue date: development 180,356 / purged 657 / open 535 / held-out 29,287 (from 2025-01-01). Read only through `read_split`;
  held-out reads are logged.
- Claim lineage: guidance restated in later filings is grouped (8,323 scored rows = 4,832 claims).
- Coverage: revenue is 7.5 % of forward-looking rows, 84 % of it tier 3; non-GAAP is logged, not scored.
- **Figure:** rows by metric family and by split.
- Source: `docs/experiments/ms3-label-coverage.md`, `docs/plans/milestone3/05-api-cloud-run-monitoring.md` (split counts).

### 5. What the labels show: tiers and the second metric (ewu18)
- **Message:** specific guidance is met more often, so a rate on tier 3 alone overstates how often companies deliver.
- Tier ladder on one directional rule (development, rows): tier 3 **90.4 %**, tier 2 **75.3 %**, tier 1 **74.4 %** met (Wilson intervals
  do not overlap between tier 3 and the others).
- Second metric family (D6): capex has 2,353 scorable claims at 180 companies, gross margin 555 at 60; gross margin can be scored now,
  capex needs a new processed column.
- Caveats: rows not claims; most companies grow most years; the rule (ADR-0027) is still proposed.
- **Figure:** the three tier bars with intervals.
- Source: `docs/experiments/ms3-tier-ladder.md`, `docs/experiments/ms3-resolver-counts.md`.

### 6. Predictor v0: target, model, uncertainty (longtimenos)
- **Message:** we predict *how far* the outcome lands from the guidance, with a calibrated range, using only what was public at t0.
- Target (ADR-0028): the realized surprise against the guidance midpoint; the verdict flips at a known threshold, which gives p(met).
- Model: LightGBM quantile regression (0.05 ... 0.95) + split-conformal calibration per claim kind -> 80 % intervals.
- Features: the claim and its wording, the company's first-reported XBRL history, its record on earlier claims; no prices.
- Evaluation: rolling folds, test years 2019-2024 (train before Y-1, calibrate on Y-1, test Y); development only; baselines B1 always
  met, B2 base rate, B3 guidance midpoint, B4 prior surprise.
- **Figure:** the fold diagram, and one claim's predicted range against its guidance range.
- Source: `docs/experiments/ms3-predictor.md` "Setup", ADR-0028.

### 7. Results against the baselines (longtimenos)
- **Message:** the model beats the guidance on the value, not the base rate on the yes/no.
- 2,501 test claims at 131 companies, 79.8 % met.
- Value: MAE 4.377 vs midpoint 4.633, difference -0.256 [-0.459, -0.083] -> better.
- Probability: Brier 0.1591 vs base rate 0.1626, -0.0035 [-0.0105, +0.0032] -> not better, so the API serves the base rate as the probability.
- Intervals: 80 % coverage 0.801 pooled, but 0.49 in 2020; adaptive conformal (ACI) did not fix that year. Every variant tried is
  reported (base+macro, linear, ACI).
- **Figure:** MAE and Brier differences with intervals; coverage by year.
- Source: `docs/experiments/ms3-predictor.md` "Results" and "Variants".

### 8. Tracking and serverless training (emilyyyliuu)
- **Message:** every training run is tracked and can be rerun from the README with the same numbers.
- W&B logs config, seed, data versions, code commit and metrics for every run.
- Training image in Artifact Registry; a Vertex AI custom job (`claimledger-train_20261109_033032_277a7dfa3c7d`, us-central1).
- Reproduction: same metrics on a Mac, under Docker and on Vertex (tolerance 1e-6).
- Multi-GPU (C3.3): not applicable; the predictor trains in 192.9 s on one CPU machine.
- **Figure:** `docs/evidence/ms3/m3-04_wandb_run_vertex.png`.
- Source: `deploy/vertex/README.md`.

### 9. The Vertex AI pipeline (emilyyyliuu)
- **Message:** a model reaches the API only through a pipeline that checks for leakage and quality.
- prepare (leakage gate: split boundary, purge, no feature after t0, held-out untouched) -> train -> evaluate (quality gate) -> export to `models/<run_id>/`.
- Run `claimledger-predictor-train-20261110145729`, all steps succeeded; W&B `pipe_20261110_195722_011a05a5f686`.
- Training reads only development rows; no held-out read was logged.
- **Figure:** `docs/evidence/ms3/m3-04_vertex_pipeline_graph.png`.
- Source: `deploy/vertex/README.md`, `docs/plans/milestone3/03-vertex-pipeline-and-tracking.md`.

### 10. API on Cloud Run, monitoring, live demo (juyuanjuyuan)
- **Message:** a public, read-only API serves every claim, its verdict, its source sentence and the model's range.
- Contract v1 (`docs/api/openapi.yaml` 1.1.0): health, ready, version, companies, claims, ledger, `POST /v1/predict`.
- Serves the label store (339 companies) and the M3-04 predictions; held-out claims show verdicts, predictions withheld (ADR-0025).
- Ops: `deploy.sh` deploy / rollback / revisions; a redeploy and rollback rehearsed, the runbook run by a second person; public
  read-only (ADR-0024, accepted by the TF). Monitoring: Cloud Logging request lines, 422 warnings with request id.
- Tests: every stage's suite passes; API 219 tests, 97 % coverage.
- **Demo (about 60 s):** `/docs` -> Apple's ledger (`GET /v1/companies/0000320193/ledger`) -> a missed claim with its source sentence
  (`aa92b2ea71eaa78b0f5d#1`, FY2020Q2 revenue) -> `POST /v1/predict` on an open claim (the one `scripts/smoke_cloudrun.py` picks; choose
  it at rehearsal). Fallback if the network fails: `docs/evidence/ms3/cloudrun_curl_20261111.txt`.
- Source: `deploy/cloudrun/README.md`, `docs/evidence/ms3/README.md` (C3.4, C3.6, C3.7).

### 11. Gaps and MS4 (paranxia919)
- Not done or not verified: the extraction review is not documented; no verdict audit yet (M3-01.9); the README has not been cold-run
  by a second person (M3-06.5); 11 companies held (D7).
- MS4: the second metric family (D6), an extraction quality set, the frontend, the LLM baseline on the held-out set (M4-02).
- No single company "trust score": company x metric x horizon, next to the peer rate, with the sample size.

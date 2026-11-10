# ADR-0026: W&B is the experiment tracker, and Vertex AI training runs on CPU only under a USD 10 cap (D4; D10 Vertex line item)

- Status: accepted
- Date: 2026-11-08
- Raised by: emilyyyliuu (M3-03 owner), in `docs/worklog/emilyyyliuu/1108.md` and PR #111; D4 and D10 in the roadmap decision register
- Decided by: the team in the group chat on 2026-11-08 (proposal by emilyyyliuu, agreed by the team; relayed by emilyyyliuu)

## Context
- M3-03 needs a tracker (C3.1: "W&B or an equivalent") and Vertex AI training and pipeline runs (C3.2, C3.5). Both waited on D4 and
  the Vertex line item of D10, due 2026-10-27 and still open on 2026-11-08, one day before the MS3 code freeze.
- D10's Cloud Run line item was decided on 2026-11-06 by the M3-05 owner (USD 10 for `claimledger-api` and its images). The Vertex and
  GKE line items were open.
- The outcome predictor is a small tabular model (ADR-0005; D8 open, quantile linear or gradient-boosted models proposed): the
  development rows of `labels_20261106_r1` train in seconds to minutes on a laptop CPU. No GPU work is planned for MS3.

## Options
**D4, tracker**
1. **Weights & Biases** (named by the course and by the team proposal): free tier, a few lines of code, works the same locally, in a
   Vertex job and in a pipeline step; offline mode for tests.
2. Vertex AI Experiments: closer to GCP, weaker run comparison and screenshots for the course evidence.
3. MLflow: needs a tracking server we would host.

**D10, Vertex line item**
1. **CPU only, one capped budget for M3-03**, every submission confirmed by the M3-03 owner.
2. GPU machines: no use for a tabular model of this size; adds cost and quota requests.
3. No Vertex at all (local training only): fails C3.2 and C3.5.

## Decision
- **D4: W&B (option 1).** One team project for the course (entity and project names recorded in the M3-03 README section). Every
  training or evaluation run logs the M3-03.1 contract: config, seed, processed run id, label-store run id, code commit, metrics and
  the artifact URI. Runs never log filing text or credentials. The API key stays on the operator's machine (`wandb login`) or reaches a
  Vertex job through an environment variable or Secret Manager, never through git or an image. Tests use W&B offline mode.
- **D10, Vertex line item: CPU only (option 1).** Machine type `n1-standard-4` (or `e2-standard-4`), region `us-central1` (the bucket's
  and Cloud Run's). **USD 10 in total for all M3-03 custom jobs and pipeline runs in MS3**, at list price, including Artifact Registry
  storage of the training images. Every job has a maximum run time of 30 minutes. Every submission is confirmed by the M3-03 owner
  (AGENTS.md section 6.3); the cost of each run is recorded in `docs/experiments/ms3-costs.md` (M3-03.7).
- Not decided here: D10's GKE line item (2026-11-17), any GPU use (needs its own approval), and D8.

## Consequences
- M3-03 tasks .1, .2, .4 and .5 can start; C3.3 (multi-GPU or distributed training) is stated as not applicable, with the measured
  CPU run times (M3-03.9).
- Everyone who runs training needs a W&B account in the team project; the key is personal.
- If the M3-04 model turns out to need more than CPU within the cap, that is a new approval, not a change of this ADR's cap.

## Rollback plan
- Tracker: the M3-03.1 record is also written as a JSON file next to each run's artifacts, so dropping W&B loses only the web view.
- Budget: stop submitting jobs; delete the training images from Artifact Registry if storage matters (a person's call, AGENTS.md section 6.2).

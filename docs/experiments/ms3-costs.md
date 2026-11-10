# MS3 compute costs: M3-03 Vertex AI training (M3-03.7)

- Budget: ADR-0026, **USD 10 in total** for all M3-03 Vertex AI custom jobs and pipeline runs in MS3, CPU only, including Artifact
  Registry storage of the training images; 30-minute maximum run time per job; every submission confirmed by the M3-03 owner.
- Entry: `docs/worklog/emilyyyliuu/1108.md` "M3-03: W&B tracking, a Vertex AI training job and a Vertex AI pipeline"; the M3-04
  predictor's run: `docs/worklog/longtimenos/1110.md`.
- **Estimates, not billed amounts.** Durations come from the Vertex AI API (`gcloud ai custom-jobs list`, 2026-11-09; the Vertex AI SDK, 2026-11-10). Costs use the
  list rates below and bill each job from creation to end (an upper bound: Vertex bills from resource start). The billing console has not
  been checked yet; replace the estimate with the billed amount when it appears (billing data lags about a day).
- No LLM or other API spend in M3-03: the training step reads the published label store only. Extraction and LLM-baseline costs are
  recorded by their own tasks (shard runbook, M2-09, M4-02).

## Rates used (us-central1, list price as assumed on 2026-11-09; check before reuse)
| Item | Rate |
|---|---|
| Vertex AI custom training, `n1-standard-4` | about USD 0.22 / hour |
| Vertex AI pipeline step machine, `e2-highmem-2` (chosen by Vertex for CPU 2 / memory 8 GB) | about USD 0.11 / hour |
| Vertex AI Pipelines run fee | USD 0.03 / run |
| Artifact Registry storage | USD 0.10 / GB-month (first 0.5 GB free) |

## Runs
| When (UTC) | What | Result | Billed time (create to end) | Est. cost |
|---|---|---|---|---|
| 11-09 03:30 | custom job `2742084770203697152`, `n1-standard-4`, image `277a7dfa3c7d` | succeeded (31 s training) | 711 s | 0.04 |
| 11-09 03:59 | pipeline `...-20261108225941`, image `3da4a22b3ab3` | failed at train (seed as float) | 2 steps, 479 s | 0.04 |
| 11-09 04:10 | pipeline `...-20261108231058`, image `88aa3c1441bf` | failed at train (same cause) | 2 steps, 339 s | 0.04 |
| 11-09 04:28 | pipeline `...-20261108232821`, image tag not pushed | failed at image pull, no machine | 0 | 0.03 |
| 11-09 04:30 | pipeline `...-20261108233044`, image `39e2d94873df` | failed at export (W&B symlinks) | 4 steps, 824 s | 0.06 |
| 11-09 04:48 | pipeline `...-20261108234803`, image `616523332004` | **succeeded**, 5 min 52 s | 4 steps, 315 s | 0.04 |
| 11-10 19:57 | pipeline `...-20261110145729`, image `011a05a5f686`, the M3-04 predictor | **succeeded**, 16 min 37 s | 4 steps, 929 s | 0.06 |
| | **Vertex AI total** | | 3,597 s of machines, 6 pipeline runs | **about 0.31** |

Artifact Registry: the `claimledger` repository grew from 839.6 MB (M3-05 API images) to 2,648.8 MB with five `predict-train` images
(they share most layers), about 1.8 GB or **about USD 0.18 a month** until old tags are deleted (a person's call, ADR-0026 rollback). The M3-04 image `011a05a5f686` (2026-11-10) added 340.8 MB
(2,802.9 to 3,143.7 MB), about USD 0.03 a month.
GCS: the outputs under `models/` and `runs/vertex_pipelines/` are a few hundred kB.

**Total against the USD 10 cap: about USD 0.31 of Vertex AI plus about USD 0.21 a month of image storage.** No GPU was used.

## Stop limits
- Custom jobs stop after 30 minutes (`scheduling.timeout: 1800s`). Pipeline steps stop after 30 minutes since the review fixes of
  2026-11-09: each step's command runs under `timeout 1800` (`pipeline.py` `STEP_TIMEOUT`; KFP has no per-task timeout). The limit
  bounds a step's run time, not Vertex's machine provisioning. The five pipeline submissions of 2026-11-09 ran **without** a step limit; their
  steps took seconds to minutes. The run of 2026-11-10 had it.
- `deploy/vertex/train.sh` refuses to push or submit from uncommitted tracked changes and refuses to submit an image that is not in the
  registry.
- Each submission is confirmed by the M3-03 owner in chat and logged in the work log with its job id.

# Runbook: incremental update, from new SEC filings to served predictions (M5-04)

The commands of one incremental update, in order, as first run on 2026-11-23 (`docs/worklog/longtimenos/1123.md`, "M5-04"). Run from
the repository root. Every bucket write is create-only (ADR-0017); a new run id each time. The held-out split is read by none of
these steps.

| Step | Writes | Where it runs |
|---|---|---|
| 1. Ingest new filings | `raw/edgar*/`, `runs/run_report_*.json` | any machine with ADC and an SEC contact |
| 2. Audit run of the new raw state | `ingest_outputs/audit/runs/<audit id>/` (small files in git), `audit/<audit id>/` | GCP VM (needs the raw cache) |
| 3. Processed run | `processed/<proc id>/` | GCP VM build, upload from a machine with ADC |
| 4. Extraction of the new filings only | `extractions/<ext id>/` | the runner's machine (Claude Code login) |
| 5. Readers on what the new filings add | `docs/evidence/m4/...` | same |
| 6. Label run | `labels/<label id>/` | any |
| 7. Serving predictions | `models/<serve id>/` | GCP VM for the dynamic probability (TabPFN) |

## 1. Ingest (`src/ingest/ingest_edgar.py`)
The SEC contact goes on the command line only; the run report records it as `<not recorded>` (ADR-0001).

```bash
uv run --project src/ingest --frozen python src/ingest/ingest_edgar.py --bucket claimledger \
    --universe-csv data/universe/universe_ingest_all.csv --start <last stored filing date> \
    --release-scan-since <same date> --max-rps 8 --user-agent "<name> <contact e-mail>" --dry-run   # then without --dry-run
```
Check: 0 failures, the counts of the dry run, 0 overwrites.

## 2-3. Audit run and processed run (GCP VM)
One VM (n2-standard-16, read-only storage scope, no user credentials, 200 GB) lists the three EDGAR prefixes, downloads the raw cache
(every file checked against its sha256 metadata), runs the audit (`python -m src.audit.run run --run-id <audit id> --inventory
ingest_outputs/raw_cache/_inventory_raw.jsonl --compare-with ingest_outputs/audit/runs/<previous audit id>`; it reads acceptance times
it lacks from SEC with `$SEC_USER_AGENT`, given in the build command's environment only), then `pytest tests/process`, then
`python -m src.process.run --stage all --run-id <proc id> --workers 16` (it reads the audit run whose raw digest equals the
inventory's), then `pytest tests/process` again with the run present. The audit run directory, the tracked
`ingest_outputs/audit/sec_cache/edgar_index_accepted.csv` and the processed run are copied back.

On the Mac: `python -m src.audit.run upload --run-id <audit id>`; compare the processed run with the previous one (every row of the
filings known before must be identical, exact comparison by key); rebuild `ingest_outputs/raw_cache/_inventory_raw.jsonl` by listing the
three prefixes (its digest must equal the manifest's); `python -m src.process.run --stage upload --run-id <proc id>`; read
`manifest.json` back. The CPU quota of the project is 32 vCPUs in all regions: a second VM waits until the first one is deleted. While the GKE cluster exists (until its teardown after the course grades are final) it holds 4 of them and Google denied an increase on 2026-12-09, so the template is made with `MACHINE_TYPE=n2-highmem-16` (16 vCPU, the same 128 GB; a run takes longer, inside the VM's 8 hours).

## 4. Extraction of the new filings
A config copied from the last frozen one with only the run id, processed run, shard file and upload changed
(`src/extract/config/extraction_inc20261123.yaml`). The shard is every in-scope filing in no earlier shard file:

```bash
uv run --project src/extract --frozen python scripts/d25_shards.py --config src/extract/config/<config>.yaml --new \
    --done data/extraction/shards_v1.json data/extraction/shards_d25.json data/extraction/shards_d25b.json \
    data/extraction/shards_d25c.json data/extraction/shards_d25d.json
```
Then `preflight --allow-user-claude-md` (the runner's `--setting-sources project` keeps the user CLAUDE.md out), `run --shard 1`,
`status`, `pack`, `upload` as in `docs/extraction/d25_runbook.md` (section `ext_doc_v1_d25b`). On 2026-11-24: 237 filings, USD 54.84 at
list price, one wait for the Claude usage window (the runner resumes by itself); keep the Mac awake (`caffeinate -i -s`).

## 5-6. Readers and the label run
Match new withdrawal candidates to the earlier scan by `accession` and `sent_id`: `candidate_id` is a running number and shifts. Give
the new ones a prefixed id (`inc<date>_w...`) and append their answers to a copy of the last answers file. Before the new label run,
rebuild the last label run with its own inputs (it must reproduce its sha256), then build the same inputs on the new processed run
(the processed run's effect alone), then the full new run. On 2026-11-24 the new processed run changed no development or purged row.
Withdrawal scan of the new processed run; candidates already classified must match the earlier scan; new ones are classified with the
frozen `withdrawal_classify_v1` configuration and appended to a copy of the last answers. M4-12 and M4-13 read development and purged
rows only: their `select` on the new rows decides whether they have anything to read. Then `label_store build --schema label_store_v5`
with every extraction run and evidence directory, `check.py labels --previous <last label run>`, and `label_store publish`.

## 7. Serving predictions
`src/predict/serve.py` (stage predict): `t0` (the predictor the newest pointer under `models/_pointers/predictor/` names, ADR-0047;
the state file's `models.a0` when no pointer exists; for `src/api/bundle.py --predictions`), `dynamic` (the frozen B2p per
horizon, on a GCP VM), and M4-15's family models; then the API's serving bundle (`src/api/bundle.py`). See `src/predict/README.md`,
"Serving live claims".

## Automated weekly run (M5-04.9, ADR-0017 amendment of 2026-11-24)
Steps 1-7 plus the API release run unattended in one image on a VM (`deploy/refresh/refresh.sh`; the VM deletes itself). Cloud
Scheduler job `claimledger-refresh` starts it on Mondays 08:00 UTC (enabled 2026-11-27 on image `6b649a78152d`, after test run 10,
`refresh_20261126_r5`, released; since 2026-11-30 image `a78752901c95`, template `claimledger-refresh-a78752901c95`, built from `main` with contract 1.4.0). Each run starts from the newest `gs://claimledger/runs/refresh/*/state.json` and writes its
record to `runs/refresh/<run id>/` (`final.json`, `logs/`). A run releases only if every step and the gate (`scripts/weekly_refresh.py
gate`) pass; otherwise Cloud Run traffic stays where it was. Extraction runs the Claude Code CLI under longtimenos' Claude
subscription (token from `claude setup-token` in Secret Manager `claude-code-oauth-token`, passed to the container by name; ADR-0017
amendment of 2026-11-27, after Vertex AI refused the quota). A usage limit at the preflight is retried every 10 minutes for at most 4 hours; a usage-limit wait longer than 2 hours during
extraction fails the run. Extraction
is skipped when the token is missing or until the A2 comparison has passed (gate object `runs/refresh/_gates/a2_comparison_passed.json`). The A2 comparison passed on 2026-11-27
(work log `docs/worklog/longtimenos/1127.md`).

```bash
deploy/refresh/setup.sh status                 # scheduler job, a running VM, newest run records
deploy/refresh/setup.sh build <commit>         # [SIDE EFFECT] new image after a code change, then:
deploy/refresh/setup.sh template <commit>      #   template that may release
deploy/refresh/setup.sh schedule <commit>      #   point the Monday job at it (or `run-now <commit>` for one run now)
```

The run never logs in to WRDS (an unattended login cannot approve Duo; on 2026-11-26 this locked the account). When WRDS has newer
I/B/E/S or Compustat data, a member runs `deploy/refresh/wrds_pull_local.sh` on their own machine (create-only upload to
`raw/ibes/<UTC day>/` and `raw/compustat/<UTC day>/`); the next run reads the newest pull. Gates (state file): the analyst
probability is "not available" when the consensus is older than 120 days or the claim is more than 90 days before its expected
release; the combined probability when the consensus is older than 60 days.

## Model in service, rollback and kill switch (M5-03)
- **Which predictor is served.** The weekly run serves the model the newest pointer names (`scripts/weekly_refresh.py model-a0`; the run
  records it as `model_a0` in its outcomes and as `a0_source` in the serving manifest). `scripts/smoke_cloudrun.py --expect-model`
  checks that `/v1/health` reports it. GKE serves the bundle of a serving run (`deploy/gke/gke.sh`, `SERVING_RUN`, `docs/deployment.md`),
  so the model reaches GKE with the next serving run.
- **Rollback.** A new pointer that names an earlier promoted run (create-only; nothing is deleted or overwritten), then a refresh run:
  ```bash
  deploy/vertex/rollback.sh <earlier run id> "<reason>"     # [SIDE EFFECT] one create-only pointer
  deploy/refresh/setup.sh run-now <commit>                  # [SIDE EFFECT] or wait for the Monday run; then gke.sh with the new SERVING_RUN
  ```
  `src.predict.steps rollback` refuses a run that no earlier pointer named, the run already in service, or an empty reason.
- **Decision records.** Every gate writes `gate.json` (decision, reasons, figures) to the pipeline root and to
  `gs://claimledger/runs/ml_workflow/<run id>/` (create-only), and logs it to W&B (job type `gate`) when `WANDB_MODE` is set.
- **Job cap.** The retrain job stops before submitting when 4 pipeline runs already started in the last 7 days
  (`uv run --project src/predict python -m src.predict.ci budget`; `src/predict/config/ml_workflow.yaml`).
- **Kill switch.** Set the repository variable `ML_WORKFLOW_ENABLED` to `false` (GitHub, Settings, Variables) to stop retraining on
  `main`; pause the Cloud Scheduler job to stop the weekly run: `gcloud scheduler jobs pause claimledger-refresh --location=us-central1`.

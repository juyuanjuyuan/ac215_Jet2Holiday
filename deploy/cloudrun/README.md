# Cloud Run deployment of the API (M3-05.3, M3-05.4)

Runbook for deploying, redeploying, rolling back and monitoring the Claim Ledger API on Cloud Run. The commands live in
`deploy/cloudrun/deploy.sh` (run `deploy/cloudrun/deploy.sh` with no argument for the list). Plan: `docs/plans/milestone3/05-api-cloud-run-monitoring.md`.
Contract: `docs/api/openapi.yaml` (ADR-0021). The deployed service also serves it at `/docs`.

## What is deployed

Live since 2026-11-03: https://claimledger-api-y4o5dixf6a-uc.a.run.app (`deploy.sh url`; Cloud Run also gives the same service the
address https://claimledger-api-663206877183.us-central1.run.app). Send the teaching staff `<url>/docs`: the root `/` is not a route and returns 404.

- One image, `us-central1-docker.pkg.dev/ac215-508218/claimledger/api:<commit>`, built from `deploy/cloudrun/Dockerfile` for `linux/amd64`.
- The data is **baked into the image** (M3-05's MS3 default; loading from GCS is M5-03). Since M3-05.2 that data is the serving
  bundle `out/api_bundle`, which `deploy.sh bundle` builds from the label store `LABEL_RUN` (default `labels_20261106_r1`, 339
  companies). Since 2026-11-08 the bundle includes the **held-out claims with their verdicts** (ADR-0025, the owner's decision;
  `INCLUDE_HELDOUT=1` is the default; predictions for them are `withheld`; AGENTS.md section 5 forbids using them for model work).
  `INCLUDE_HELDOUT=0 deploy.sh bundle` builds a bundle without them, and held-out claims then answer 404 (revision
  `claimledger-api-00004-kqh` was built that way). See `src/api/README.md`, "Label-store mode". The bundle's data version line names the label run,
  the processed run, the extraction runs and the bundle hash, and is in every response as `data_version`. A data change therefore
  means a new bundle, a new image and a new revision. Before 2026-11-07 the image served the 5-company sample (revisions up to
  `claimledger-api-00003-mj2`).
- `model_version` comes from the bundle. Since 2026-11-08 (revision `claimledger-api-00006-wf9`) it is
  `m3-04-v0:m304_v0_base_20261108_r1`: `PREDICT_RUN=m304_v0_base_20261108_r1` bakes in the M3-04 v0 batch predictions, and the
  API shows their value and 80% interval. `POST /v1/predict` still returns the development base rate as the probability (D8
  proposal; ADR-0021 decision 7). A bundle built without `PREDICT_RUN` reports `baseline`.
- Since 2026-11-24 the bundle can bake in the **serving tables** instead (`SERVING_RUN=serving_<date>_r<N>` with
  `SERVING_MANIFEST_SHA256`, the `serving` hash in `data_versions.yaml`; `docs/runbooks/serving-predictions.md`): A0's value and
  interval, B2p's dynamic probability and M4-15's family probabilities. `bundle` checks the manifest's hash and label run before the
  large downloads, and passes each table's sha256 and A0's model version from the manifest to the builder. Live since 2026-11-24:
  revision `claimledger-api-00009-84g` (commit `c8d2713d3f4f`) serves `labels_20261124_r1` with `serving_20261124_r1`, model version
  `m3-04-v0:m401_A0_frozen_20261123_r1` (`docs/evidence/m5/serving_20261124_r1/deploy_20261124.txt`).
- M4-11.6 (contract 1.3.0, deployed 2026-11-27 by the weekly run, revision `00017-cel`): when a serving run's manifest lists `predictions_analyst.parquet`, `bundle` passes it as
  `--analyst`, and the API shows `analyst_probability` (ADR-0041's consensus-only model) beside `dynamic`.
- Likewise `predictions_combined.parquet` becomes `--combined` and the API's `combined_probability` (B2, B2px or B2p). A run without
  either table gives a bundle whose block says "no ... in this deployment"; the image always copies `analyst.parquet` and `combined.parquet`.
- Contract 1.4.0 (M4-05, ADR-0048): `bundle` also writes `ladder.json` and `calibration.json` (from committed metric files) and, by
  default, passes M4-13's committed web evidence (`WEB_EVIDENCE`, default `docs/evidence/m4/non_numeric_pilot/v3_full/verdicts.csv.gz`;
  `WEB_EVIDENCE=` builds without it), so web-sourced verdicts carry their pages' retrieval time and hash. First deployed 2026-11-30 as
  revision `claimledger-api-00019-baz` (commit `5694ecd7a410`), `labels_20261126_r5` with `serving_20261126_r2`, candidate then traffic,
  smoke 17/17 (`docs/evidence/ms4/api_1_4_0/`). Live since the weekly rerun `refresh_20261130_r2` of 2026-11-30: revision
  `claimledger-api-00021-zif` (code `a7875290`), `labels_20261130_r1` with `serving_20261130_r1`, smoke 17/17
  (`docs/worklog/longtimenos/1130.md`).
- M4-05.9: `EXPLANATIONS` (a local `explanations.jsonl` or its `gs://claimledger/...` URI, copied read-only) with
  `EXPLANATIONS_SHA256` adds M4-10's cached LLM explanations to the bundle (`src/api/bundle.py --explanations`; the image copies
  `explanations.jsonl`). The API serves one only while it shows the probability it was written for, else the template; `bundle.json`
  key `explanations` counts the kept and dropped lines. Unset (the weekly refresh today): the template only.
- Contract 1.5.0 (ADR-0051): with `SERVING_RUN`, `PUBLISHED_RUNS` (default `auto`: every `gs://claimledger/models/serving_*` run that
  sorts before `SERVING_RUN`; or run ids separated by spaces; empty: none) copies each earlier run's `manifest.json` and
  `predictions_dynamic.parquet` (read-only) and passes them to `bundle.py --published`. The image copies `published.parquet`, and the
  claim page charts those values. The weekly refresh runs `deploy.sh` from its own image, so this starts only after that image is
  rebuilt from a commit that has it.
- Runtime: 1 vCPU, 1 GiB, concurrency 20, request timeout 30 s, **min 0 / max 2 instances**, CPU only while a request runs.
  Load-tested 2026-12-08 (revision `00023-lut`, 24 workers for 300 s from fresh instances): 22,078 requests, 0 errors, memory at most
  0.38 of 1 GiB, no OOM kill, so 1 GiB stays (`docs/evidence/ms5/cloudrun_memory/`; the GKE pods needed 2 GiB because their bundle adds
  M4-10's explanations, about +150 MiB, and their figure is measured differently). The
  runtime service account `claimledger-api@ac215-508218.iam.gserviceaccount.com` has **no roles**, because the service reads no GCP resource.
- Settings are environment variables of `deploy.sh`: `PROJECT` (`ac215-508218`), `REGION` (`us-central1`), `REPO` (`claimledger`),
  `SERVICE` (`claimledger-api`), `AUTH` (`public` or `iam`), `MIN_INSTANCES` (0), `MAX_INSTANCES` (2), `MEMORY` (`1Gi`).

## Before the first deploy (decisions and approvals)

| Item | Why | Default |
|---|---|---|
| D10 cost line | AGENTS.md 6.3: a new Cloud Run service and an Artifact Registry repository are spending | decided 2026-11-06 by the owner: USD 10 until the end of the course (roadmap D10 row); above it, scale down or stop the service and ask |
| D11 auth | public read-only vs only invited accounts | `AUTH=public` (there is no personal data, and max instances cap the load); decided for MS3 2026-11-07, the TF accepted it (ADR-0024) |
| Who runs it | needs a person's `gcloud` login | the M3-05 owner; a second person repeats it once (M3-05 acceptance; done 2026-11-04 by paranxia919, PR #95) |

Expected cost at list price (check https://cloud.google.com/run/pricing): with min 0 instances and CPU billed only during requests,
demo traffic stays inside Cloud Run's monthly free tier (180,000 vCPU-seconds, 360,000 GiB-seconds, 2 million requests per billing
account), so about $0. Artifact Registry storage is $0.10 per GB-month above 0.5 GB, and each image is a few hundred MB. The worst
case is the cap: 2 instances kept busy around the clock is about $70 per instance-month. A billing budget alert in the console guards
against that.

## Prerequisites (once per machine)

- `gcloud` (Google Cloud CLI), Docker Desktop with `buildx` (check `docker buildx ls` lists `linux/amd64`), `make`, `uv`, `python3`.
- A login: `gcloud auth login`, then `gcloud config set project ac215-508218`. The login expires: `Reauthentication failed` means log in again.
- Roles in `ac215-508218`: the project's Owner or Editor covers everything. Otherwise you need Cloud Run Admin, Artifact Registry
  Administrator (Writer once the repository exists), Service Account User on the runtime account, Service Usage Admin (to enable the
  APIs) and Service Account Admin (to create the runtime account).

## First deploy

```bash
deploy/cloudrun/deploy.sh check      # read-only: login, project, APIs, bucket region, repo, service account, service
deploy/cloudrun/deploy.sh setup      # [SIDE EFFECT] only what is missing: 2 APIs, the repo, the service account; always: docker login to the repo
deploy/cloudrun/deploy.sh bundle     # read-only on GCS: the label store and its inputs (about 380 MB) -> out/api_bundle
deploy/cloudrun/deploy.sh build      # local linux/amd64 image; refuses uncommitted changes in src/api, docs/api, deploy, data/sample
deploy/cloudrun/deploy.sh push       # [SIDE EFFECT] push to Artifact Registry
deploy/cloudrun/deploy.sh deploy     # [SIDE EFFECT] new revision, all traffic to it; prints the URL
python3 scripts/smoke_cloudrun.py "$(deploy/cloudrun/deploy.sh url)" --expect-commit "$(git rev-parse HEAD)" --out docs/evidence/ms3/smoke_cloudrun.txt
```

`make deploy-cloudrun` runs build, push, deploy and the smoke test in one go (`deploy.sh all`); its smoke test waits until
`/v1/version` names the commit just deployed (up to 60 s) and fails if it never does.
The `check` line "bucket region" answers M3-05 assumption 1. The service runs in `us-central1` either way, because it reads nothing
from the bucket. On a second machine, where everything exists, `setup` only lets docker push to the repository.

## Redeploy (after a code or data change)

Commit, then `deploy/cloudrun/deploy.sh bundle` (if the label store, the predictions, `src/api/bundle.py` or `src/api/rows.py` changed;
a new label store: `LABEL_RUN=<run> deploy/cloudrun/deploy.sh bundle`; with the M3-04 predictions:
`PREDICT_RUN=<run> PREDICTIONS_SHA256=<hash> deploy/cloudrun/deploy.sh bundle`; with the serving tables:
`LABEL_RUN=<run> SERVING_RUN=<serving run> SERVING_MANIFEST_SHA256=<hash> deploy/cloudrun/deploy.sh bundle`) and `make deploy-cloudrun`. Each deploy is a new revision
tagged with the commit. The previous revision stays and can take the traffic back.

If the traffic was pinned by a rollback, `gcloud run deploy` prints "revision [<the pinned one>] has been deployed and is serving 100
percent of traffic" although it just created a new revision with 0%. Ignore that line: the script then routes all traffic to the newest
revision, and the `Traffic:` block it prints after "Updating traffic" is what counts.

## Rollback and forward

```bash
deploy/cloudrun/deploy.sh revisions                  # revision names, their commit label, and where traffic goes
deploy/cloudrun/deploy.sh rollback <revision-name>   # [SIDE EFFECT] 100% of traffic to that revision (same: make rollback-cloudrun REVISION=<name>)
python3 scripts/smoke_cloudrun.py "$(deploy/cloudrun/deploy.sh url)" --expect-commit <its COMMIT from revisions>
deploy/cloudrun/deploy.sh latest                     # [SIDE EFFECT] forward again: 100% to the newest revision, following later deploys
python3 scripts/smoke_cloudrun.py "$(deploy/cloudrun/deploy.sh url)" --expect-commit <the newest revision's COMMIT>
```

A traffic change reaches every request a few seconds after gcloud prints "done" (in the second run, the first smoke request after a
rollback was still answered by the old revision). `--expect-commit` waits until `/v1/version` names that commit, then checks it.
A rollback pins the traffic (`revisions` shows the LATEST column empty). `rollback <newest>` also works as a forward step but stays
pinned; `latest` (`update-traffic --to-latest`) unpins it. The next `deploy` routes all traffic to the newest revision in either case.

## Monitoring: what is monitored, where to look

Every request writes one JSON line to stdout. Cloud Run sends it to Cloud Logging, which parses these fields: `severity` (INFO,
WARNING for 4xx, ERROR for 5xx), `message: "request"`, `request_id` (also the `X-Request-ID` response header and the error body's
`request_id`), `method`, `route` (the path template), `path`, `status`, `latency_ms`, `data_version` and `model_version`. A 5xx line
also carries `error_type` and `stack_trace` (file, line and code; no values). The line never holds filing text, query values or a
request body, and the tests assert it (`tests/api/test_v1.py`). Cloud Run also writes its own request log (`logName` ending in
`run.googleapis.com%2Frequests`, field `httpRequest`), which does hold the full URL with the query string; the application's line is the one
with `jsonPayload.message="request"`.

| What | Where to look | Command or query |
|---|---|---|
| The last requests (revision, status, route, latency, request id) | Cloud Logging | `deploy/cloudrun/deploy.sh logs 20` |
| Warnings and errors (bad requests, 5xx with stack) | Cloud Logging, `severity>=WARNING` | `deploy/cloudrun/deploy.sh errors 20` |
| One request a user reports | Cloud Logging, by `jsonPayload.request_id` | query below with `jsonPayload.request_id="<id>"` |
| Request count, latency percentiles, 4xx/5xx counts, instance count, CPU and memory | Cloud Run console, service `claimledger-api`, tab **Metrics** (built in, no setup) | console, or per minute from the shell: `python3 deploy/cloudrun/metrics.py --start <UTC> --end <UTC>` (memory utilisation p50/p95/p99/max, instances, 2xx/4xx/5xx, latency) |
| Start-up failures, crashes, cold starts | Cloud Run console, tabs **Revisions** and **Logs** | `deploy/cloudrun/deploy.sh revisions` |
| Which code and data are live | the service itself | `curl -s <url>/v1/version` |

Logs Explorer query (console: Logging > Logs Explorer):

```
resource.type="cloud_run_revision"
resource.labels.service_name="claimledger-api"
jsonPayload.message="request"
```

The same from the shell: `gcloud logging read 'resource.type="cloud_run_revision" AND resource.labels.service_name="claimledger-api" AND jsonPayload.message="request"' --project ac215-508218 --limit 20 --freshness 1d`.
Add `AND severity>=WARNING` for problems only. To check the error path once, send a malformed request
(`curl -s '<url>/v1/companies/0000320193/claims?metric=bogus'`): it must give one 422 in the uniform error shape and one WARNING line
with the same `request_id`.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `Reauthentication failed` / `There was a problem refreshing your current auth tokens` | the gcloud login expired: `gcloud auth login`. Do not work around it (AGENTS.md section 3) |
| revision fails, logs say `exec format error` | the image was built for arm64 (Apple silicon): build with `deploy.sh build`, which passes `--platform linux/amd64` |
| `denied: Permission "artifactregistry.repositories.uploadArtifacts" denied` on push | run `deploy.sh setup` (it runs `gcloud auth configure-docker us-central1-docker.pkg.dev`); you need Artifact Registry Writer |
| deploy fails with `iam.serviceaccounts.actAs` | you need Service Account User on `claimledger-api@ac215-508218.iam.gserviceaccount.com` |
| deploy succeeds but the URL returns 403 | the service is IAM-only (`AUTH=iam`, or the public binding failed). Call it with `TOKEN="$(gcloud auth print-identity-token)"` (the smoke script reads `TOKEN`) |
| `One or more users named in the policy do not belong to a permitted customer` | an organization policy forbids public (`allUsers`) access. Deploy with `AUTH=iam` and grant the TF `roles/run.invoker` (`gcloud run services add-iam-policy-binding claimledger-api --region us-central1 --member user:<tf-email> --role roles/run.invoker`), after agreeing it with the TF (D11) |
| `/v1/ready` returns 503 | the image lacks a bundle file: run `deploy.sh bundle`, rebuild, redeploy |
| `deploy.sh bundle` stops on the predictions table ("not a served claim", "the heldout claim", "fold of its first issue year", ...) | the table does not fit the label store it is served with (`src/api/README.md`, "M3-04 predictions in the bundle"); ask the M3-04 owner, never edit the table |
| `deploy.sh bundle` stops: "does not match the label store manifest" | a downloaded input differs from what the label store was built from: delete that file under `ingest_outputs/scratch/api_bundle_inputs/<label run>/` and run `bundle` again (it fetches only missing files) |
| the service restarts with "Memory limit exceeded" | a bigger bundle: raise `MEMORY=2Gi` for the deploy (cost noted under D10); 2026-11-07 the container used 446 MiB of 1 GiB; 2026-12-08 under 24 workers at most 0.38 of 1 GiB (`docs/evidence/ms5/cloudrun_memory/`). A bundle built with `EXPLANATIONS` adds about 150 MiB: after such a deploy, check the peak with `metrics.py` and use 2 GiB above about 0.7. The weekly run bakes `deploy.sh` into its image, so a new default reaches it only after that image is rebuilt |
| `deploy.sh build` refuses: uncommitted changes | commit first: the image tag is the commit. `ALLOW_DIRTY=1` builds a `-dirty` image for a local test, and `push` refuses it |

## Local test of the same image (no cloud)

```bash
deploy/cloudrun/deploy.sh bundle                              # once; reads GCS
ALLOW_DIRTY=1 deploy/cloudrun/deploy.sh build                 # or without ALLOW_DIRTY on a clean tree
docker run --rm -d --name claimledger-api-cr -p 8080:8080 claimledger-api-cloudrun:local
python3 scripts/smoke_cloudrun.py http://localhost:8080
docker logs claimledger-api-cr | head                         # the JSON request lines
docker stop claimledger-api-cr
```

On Apple silicon the amd64 image runs under emulation: slower, but the same image Cloud Run runs.

## Teardown (a human's call, AGENTS.md section 6.2)

Nothing in `deploy.sh` deletes anything. Teardown after the course is in M5-08. The commands are
`gcloud run services delete claimledger-api --region us-central1` and
`gcloud artifacts repositories delete claimledger --location us-central1`.

# Cloud Run API memory under load (2026-12-08)

Question: is the Cloud Run API (`claimledger-api`, the showcase fallback and the weekly refresh's release target) OOM-killed when
new instances meet 24 concurrent workers, as the GKE api pods with 1 GiB were (`docs/evidence/ms5/scaling/20261208_run1_oom/`,
PR #279)? Work log: `docs/worklog/juyuanjuyuan/1208.md`, entry "Cloud Run API under load".

**Answer: no.** With 1 GiB, 24 workers for 300 s gave 22,078 requests, all HTTP 200, on two instances that both met the load fresh; the
memory utilisation peaked at 0.38 of the limit (about 390 MiB), no instance restarted, and Cloud Logging has no "Memory limit" line.
The memory stays at 1 GiB (`deploy/cloudrun/deploy.sh` default unchanged); nothing was redeployed.

## Cloud Run run, 1 GiB (`20261208_1gi/`)

| Item | Value |
|---|---|
| Service, revision | `claimledger-api`, `claimledger-api-00023-lut` (code `a7875290`, the weekly run of 2026-12-07, `labels_20261207_r1` with `serving_20261207_r1`, no LLM explanations), 100% of traffic |
| Settings | 1 vCPU, 1 GiB, concurrency 20, min 0 / max 2 instances, CPU only during requests (unchanged) |
| Load | `deploy/loadtest/load.py` (PR #279, commit `7fd0e124`), 24 workers, closed loop, 300 s, 2026-12-08 16:39:53Z to 16:44:54Z, from a laptop over the internet; mix: ledger, company claims, open claims, peers, calibration, ladder, `POST /v1/predict` (the same heavy routes the GKE `postStart` warm-up calls) |
| Instances at the start | instance 1 started 16:38:33Z for one `GET /v1/version` (no table route); instance 2 started by autoscaling at 16:39:55Z, ready at 16:40:07Z. Both met the load with only the claims table loaded (the API loads and indexes it at startup) |
| Client result (`summary.md`, `intervals.csv`) | 22,078 requests, **0 errors**; 73.6 requests/s; p50 264 ms, p95 704 ms, p99 1,141 ms (the network round trip from the laptop included). Two 10 s intervals at the start have p99 13-16 s: requests queued on instance 2 while it started |
| Cloud Logging (`logs.txt`) | 22,079 application request lines (the load plus the discovery request), all status 200; 0 lines with severity >= WARNING; 0 lines with "Memory limit"; 1 "Starting new instance" line in the window (instance 2), no restart |
| Cloud Monitoring (`metrics.csv`, per minute) | `container/memory/utilizations`: p50 0.35, p95 0.379, **max 0.38** of 1 GiB; `instance_count` 2 active during the load; `request_count` 2xx 22,079, 4xx 0, 5xx 0 |

The memory metric is sampled, so a peak shorter than a sample could be missed. An OOM kill would still show as a "Memory limit" log
line, a new instance and failed requests, and there were none.

## Why GKE needed more (local measurement, `local_rss/`)

A warm GKE pod holds about 830 MiB (`kubectl top`), Cloud Run about 390 MiB. The GKE pods serve the M5-01.8 bundle, which adds M4-10's
cached LLM explanations (`explanations.jsonl`, 51 MB; the API serves 15,843 of them). Every claim list loads that file on first use
(`_claim_item` -> `_explanation_ref` -> `_explanations()` in `src/api/main.py`). The weekly run's bundle, which Cloud Run serves, has
no explanations (`deploy.sh` `EXPLANATIONS` unset).

The same API code on this laptop (`uv run --project src/api uvicorn src.api.main:app`, native arm64, macOS RSS sampled every second)
on the M5-01.8 bundle with and without `explanations.jsonl`, 24 workers for 90 s with the same `load.py`:

| Bundle | RSS after startup | Peak RSS under load | Requests, errors |
|---|---|---|---|
| M5-01.8 bundle without `explanations.jsonl` (as on Cloud Run) | 609 MiB | 638 MiB | 18,764, 0 |
| M5-01.8 bundle with `explanations.jsonl` (as on GKE) | 619 MiB | 787 MiB | 18,875, 0 |

The explanations add about 150 MiB (peak against peak; RSS rose 160 MiB within a second of the first claim list). macOS RSS reads higher than the container figure on Cloud Run (638 vs about 390 MiB for
the bundle without explanations), so the absolute numbers do not transfer; the difference does. The GKE figure (`kubectl top`, the container's working set) may also
include the page cache of the bundle files that the init container copied into the pod's `emptyDir`; not checked. Not measured: Cloud
Run serving the bundle with explanations.

## What this means

- Today's Cloud Run service (and the weekly run's next release, Mon 2026-12-14 08:00 UTC, which deploys with the default `MEMORY=1Gi`
  baked into its image) has about 60% headroom under this load. No change is needed.
- If Cloud Run is ever given the M5-01.8 bundle with explanations (to mirror GKE exactly), expect roughly +150 MiB. That is still under
  1 GiB on this evidence, but check it with the commands below after the deploy, and use `MEMORY=2Gi` if the peak goes above about 0.7.
- `load.py` does not open claim detail pages; they read the same tables the claim lists load, so they add no new table.

## Reproduce

```bash
python3 deploy/loadtest/load.py "$(deploy/cloudrun/deploy.sh url)" --workers 24 --duration 300 --out <dir>   # load.py: on main since PR #279
deploy/cloudrun/deploy.sh errors 50                                                                        # warnings and errors
gcloud logging read 'resource.type="cloud_run_revision" AND resource.labels.service_name="claimledger-api" AND textPayload:"Memory limit"' --project ac215-508218 --freshness 1d
python3 deploy/cloudrun/metrics.py --start <UTC start> --end <UTC end> --out <dir>                        # memory, instances, 2xx/4xx/5xx per minute
```

Local comparison: start the API with `BUNDLE_DIR=<bundle> uv run --project src/api --frozen uvicorn src.api.main:app --port 8091`,
sample `ps -o rss= -p <pid>` every second, and run `load.py http://127.0.0.1:8091 --workers 24 --duration 90`. The bundle without
explanations is a copy of the M5-01.8 bundle with `explanations.jsonl` removed (git-ignored; built by `deploy.sh bundle`, M5-01.8 in
`docs/worklog/juyuanjuyuan/1208.md` on PR #279). Files: `local_rss/{noexpl,expl}_result.txt` (KiB), `_rss.log`, `_load_summary.md`.

Cost: two instances for about 6 minutes at 1 vCPU / 1 GiB, inside Cloud Run's free tier (D10 Cloud Run line USD 10 unchanged).

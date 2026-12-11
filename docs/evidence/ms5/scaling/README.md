# Scaling demonstration on GKE (M5-01.5, course C5.1)

Manual scaling of the Claim Ledger API on the GKE Autopilot cluster `claimledger`, under steady load against the public URL
https://8-233-109-244.sslip.io. Runbook: `docs/deployment.md` section 9.

## How it was run

```bash
deploy/loadtest/scaling_demo.sh docs/evidence/ms5/scaling/20261208      # load + kubectl scale 1 -> 4 -> 1, 180 s per steady phase
uv run --no-project --with matplotlib python deploy/loadtest/plot_scaling.py docs/evidence/ms5/scaling/20261208
```

- Load: `deploy/loadtest/load.py`, 24 closed-loop workers on one laptop, over HTTPS through the load balancer. Each worker sends the
  next request as soon as the last one answers: company ledger, company claims, open claims, peers, calibration, ladder, and
  `POST /v1/predict` on an open claim (cached predictions; no LLM call per request). With a fixed number of workers, more capacity shows
  up as more requests per second and lower latency.
- Scaling: `kubectl scale deployment/api --replicas=1`, then `4`, then `1` (the script logs each command and when the ready count
  reached the target, `steps.log`). Every 10 s: `kubectl get deployment api`, `kubectl get pods -o wide`, `kubectl top pods`
  (`kubectl.log`). Kubernetes events at the end (`events.log`).
- Each api pod: 0.5 vCPU, 2 GiB (requests = limits), one uvicorn process. Image `api-code:112031811904`, data
  `api-bundle:labels_20261207_r1-09b680b52fe8` (the cut-off run of 2026-12-07).

## Result: run `20261208/` (2026-12-08 07:04-07:14 UTC)

![requests per second and latency while api is scaled 1 -> 4 -> 1](20261208/scaling.png)

| Phase | Length | Requests | Requests/s | p50 | p95 | p99 | Errors |
|---|---|---|---|---|---|---|---|
| 1 replica | 180 s | 4,382 | 24.3 | 667 ms | 2.93 s | 3.94 s | 1 |
| scaling to 4 (command to 4 of 4 ready) | 35 s | 1,380 | 39 | 307 ms | 2.56 s | 5.35 s | 3 |
| 4 replicas | 180 s | 13,699 | 76.1 | 161 ms | 1.15 s | 1.64 s | 1 |
| scaling to 1 (command to 1 pod left) | 21 s | 506 | 24 | 782 ms | 1.99 s | 2.40 s | 1 |
| 1 replica | 180 s | 4,298 | 23.9 | 493 ms | 3.31 s | 4.15 s | 0 |
| **All** | 596 s | **24,265** | | | | | **6 (0.02%)** |

What scaled and what did not:

| | |
|---|---|
| Scaled | Throughput 3.1x with 4 replicas (24.3 -> 76.1 requests/s); p50 latency 667 -> 161 ms, p95 2.93 -> 1.15 s. Each of the 4 pods ran at 290-420 mCPU of its 500 mCPU and about 470 MiB (`kubectl.log`, 07:08-07:09). Back to 1 replica, the numbers returned to the first phase's. |
| Not 4x | 3.1x, not 4x: the load is closed-loop from one laptop (24 workers over the internet), so at 4 replicas part of each request's time is the network round trip, and the pods were no longer saturated. |
| Scale-up time | 35 s from `kubectl scale --replicas=4` to 4 of 4 ready (the node had room; in run 1, Autopilot had to add a node and it took 88 s). The `postStart` warm-up loads the tables before a pod becomes ready. |
| Scale-down | 21 s until one pod was left: each stopping pod first leaves the load balancer (`preStop` 15 s, connection draining). |
| Errors | 6 of 24,265 (0.02%), all `502` from the load balancer: 3 `failed_to_connect_to_backend` in the first 11 s of the scale-up, and 3 `backend_connection_closed_before_data_sent_to_client` on `POST /v1/predict` (uvicorn's 5 s keep-alive against the load balancer's 600 s; it retries GETs but not POSTs). The second cause is fixed in `fbab111ebf00` (`--timeout-keep-alive 620`): a 120 s check after the fix had 0 errors in 2,810 requests (`docs/evidence/ms5/gke/keepalive_check_fbab111ebf00/`); that sample is small. |
| Not tested | Autoscaling (HPA, M5-01.7: stretch, cut 2026-12-11); load from more than one client machine; the frontend Deployment (static files, not scaled). |

## Run 1, kept as found: `20261208_run1_oom/` (06:50-07:01 UTC)

The first run, with 1 GiB per api pod and no warm-up, did **not** scale: 24.0 requests/s at 1 replica and 22.7 at 4, with 105 errors
(69 client timeouts at 30 s, 32 `502`, 4 incomplete reads; `20261208_run1_oom/summary.md`, chart `20261208_run1_oom/scaling.png`). The
node log had `TaskOOM` events and two of the new pods restarted (`kubectl.log`: restarts 2 and 1). A warm pod holds about 830 MiB. New
pods met 24 workers' requests before their lazily loaded tables were in memory, loaded them concurrently and went over 1 GiB; every
kill dropped the requests in flight, and the timeouts held the workers. Fix (commit `112031811904`): 2 GiB per api pod and a
`postStart` warm-up that calls each heavy route once before the pod can become ready. Run 2 above is with that fix.

A separate check of rollout, undo, restart and pod loss (0 errors in 6,662 requests) is in `docs/evidence/ms5/gke/rollout_20261208/`.

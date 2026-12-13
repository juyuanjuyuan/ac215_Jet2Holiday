# Showcase load check, 2026-12-12 (M5-06.5)

One run, kept light by the owner's call of 2026-12-12: M5-06.5 is the team's own plan, not a course item (C5.1's scaling
demonstration is `docs/evidence/ms5/scaling/README.md`, 12-08), and the showcase has no points of its own.

- Target: the showcase URL https://8-233-109-244.sslip.io, code `73165a3b` before and after the run (`/v1/version`), with the
  explanations bundle deployed on 12-12 (M5-01.8).
- Command, from one laptop over HTTPS through the load balancer:
  `python3 deploy/loadtest/load.py https://8-233-109-244.sslip.io --workers 20 --duration 120 --interval 10 --out docs/evidence/ms5/showcase/load_20261212`
- Mix: the same as on 12-08 (company ledger, company claims, open claims, peers, calibration, ladder, cached `POST /v1/predict`;
  no LLM call per request). Read-only; no cloud resource was changed.
- Replicas: not read. `kubectl` needed a new `gcloud auth login` and was not worked around (AGENTS.md section 3). The throughput
  below matches the 12-08 row at 1 API replica, and nothing has raised the count since the scale-back of 12-08.

## Result

Run `20261213T004339` (00:43:39-00:45:40 UTC, 19:43 ET on 12-12); per-10-second rows in `intervals.csv`, console in `load.log`.

| run | workers | requests | requests/s | errors | p50 | p95 | p99 |
|---|---|---|---|---|---|---|---|
| this run | 20 | 2,714 | 22.4 | 0 | 612 ms | 2.30 s | 3.02 s |
| 12-08, 1 API replica (`../scaling/20261208/summary.md`) | 24 | 4,382 | 24.3 | 1 | 667 ms | 2.93 s | 3.94 s |

## What it means for the booth

- The 20 workers are closed-loop: each sends its next request the moment the last one answers, about one request per second per
  worker. Twenty people at a booth read a page for several seconds between clicks, so they send a fraction of this. The run is a
  ceiling, and at that ceiling one replica answered every request, half of them within 0.6 s.
- Decision (owner, 2026-12-12): keep the current replicas for the showcase; no scale-up and no extra spend. The fallback stays one
  command, `deploy/gke/gke.sh scale 2 api` (needs a signed-in `gcloud`), if the booth's monitoring (`docs/showcase/booth.md`
  section 6) shows slow pages or `502`s during the slot.

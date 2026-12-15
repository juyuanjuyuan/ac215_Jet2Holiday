# Deploy on merge: evidence (M5-02.6)

`.github/workflows/deploy.yml` (M5-02.4, PR #288; runbook `docs/deployment.md` section 8) deploys every merge into `main` that changes
the API, the frontend, the contract, their Dockerfiles or the GKE manifests. Every run since it merged, from the GitHub Actions API on
2026-12-10 (16:49 ET):

| Run | Merge | Commit | Started (UTC) | Finished (UTC) | Result |
|---|---|---|---|---|---|
| [48444672243](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/actions/runs/48444672243) | #288 (`deploy.yml` itself; the first run) | `3578e207` | 2026-12-10 01:00:18 | 01:03:02 | success |
| [48450641526](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/actions/runs/48450641526) | #291 | `5cc9c696` | 2026-12-10 01:42:50 | 01:45:31 | success |
| [48499845440](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/actions/runs/48499845440) | #299 | `71d94c78` | 2026-12-10 07:55:21 | 07:58:02 | success |
| [48607973097](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/actions/runs/48607973097) | #297 | `7bf30c25` | 2026-12-10 17:45:13 | 17:48:22 | success |
| [48649199277](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/actions/runs/48649199277) | #300 | `bf078c9f` | 2026-12-10 21:43:07 | 21:45:54 | success |
| [48943956539](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/actions/runs/48943956539) | #317 | `a0848fe5` | 2026-12-12 06:53:12 | 06:55:37 | success |
| [49006150166](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/actions/runs/49006150166) | #315 | `73165a3b` | 2026-12-12 17:49:48 | 17:52:26 | success |
| [49461316073](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/actions/runs/49461316073) | #325 | `d8fa68fa` | 2026-12-15 04:13:34 | 04:16:35 | **failure, rolled back** (below) |

Merges that change only documentation (for example #302) start no run, by the workflow's path filter.

Log excerpts (live images before, build, push, apply with both rollouts, smoke):
- [`deploy_run_48444672243.md`](deploy_run_48444672243.md), the first run: `api` and `frontend` went from `36b84a3cc1b1` to
  `3578e2075278`, the bundle `api-bundle:labels_20261207_r1-f8f3f47f67a7` was kept, both rollouts finished, and the smoke test passed
  17 requests with 0 failed checks, `/v1/version` naming `3578e2075278`.
- [`deploy_run_48649199277.md`](deploy_run_48649199277.md), the latest: `bf078c9fbe34`, keeping the bundle that juyuanjuyuan redeployed
  by hand on 2026-12-09 (`api-bundle:labels_20261209_r1-094fd671cfc9`, `serving_20261209_r1`) and the live replica counts (#300);
  smoke 17 requests, 0 failed, `/v1/version` naming `bf078c9fbe34`.

The public `/v1/version` read at 16:48 ET named `bf078c9fbe348803e82abfd31483a3413913b160`, model
`m3-04-v0:m503_ci_20261209_48371207259`, labels `labels_20261209_r1`.

Related evidence by juyuanjuyuan (M5-01): `../gke/smoke_3578e2075278.txt` and `../gke/status_3578e2075278.txt` (the cluster after the
data redeploy on top of the first run's code), and `../gke/rollout_20261208/summary.md` (rollout, `kubectl rollout undo`, forward,
restart and scaling under load, 0 errors): the undo that the workflow's rollback step runs.

A failing deploy and its automatic rollback, for real: run 49461316073 (merge of #325, 2026-12-15),
[`deploy_run_49461316073.md`](deploy_run_49461316073.md). The new api pod answered `d8fa68fac45c`, so the smoke test's wait for the
commit ended; the next `/v1/version` reached the replaced pod, still Terminating (it keeps answering through its `preStop` sleep of
15 s while the load balancer drains it), which answered `73165a3b5f3f`. That one check failed and every other check passed; the rollback step rolled
`api` and `frontend` back to `73165a3b5f3f` (both rollouts finished), and the run failed. Between the two rollouts both pods served the site. Fix (ewu18,
2026-12-15): `deploy.yml` waits until no api or frontend pod is terminating before the smoke test (step `drain`; a test checks its
place). The merge of that fix redeploys `main`.

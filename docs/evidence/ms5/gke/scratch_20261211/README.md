# M5-01.6: second-person redeploy to `claimledger-scratch` (ewu18, 2026-12-11)

ewu18 is not the M5-01 owner. He followed `docs/deployment.md` (sections 3, 4, 9 and 10) on his own machine (WSL, Ubuntu 24.04,
Google Cloud SDK 594.0.1 from snap, kubectl v1.36.6 from that snap, `gke-gcloud-auth-plugin` 595.0.0 from Google's apt repository),
logged in with his own Google account. Times are UTC on 2026-12-12 (local 2026-12-11 evening, America/New_York).
Work log: `docs/worklog/ewu18/1211.md`, entry "M5-01.6". PR #313.

| Step | Command (from the repository root) | Result | File |
|---|---|---|---|
| Check | `deploy/gke/gke.sh check` | every line OK; cluster `RUNNING 1.36.4-gke.2377003`; kubectl context `none` before the next step (account redacted) | `check.txt` |
| Context | `deploy/gke/gke.sh credentials` | `kubeconfig entry generated for claimledger` | (terminal) |
| Showcase before | `deploy/gke/gke.sh status` (namespace `claimledger`, read only) | api and frontend `bf078c9fbe34`, bundle `api-bundle:labels_20261209_r1-094fd671cfc9` | `showcase_before.txt` |
| Apply | `OVERLAY=deploy/k8s/overlays/scratch NAMESPACE=claimledger-scratch TAG=bf078c9fbe34 BUNDLE_IMAGE=<the showcase's bundle> deploy/gke/gke.sh apply` | namespace, service account, ConfigMap, 2 Services, 2 Deployments, 2 PDBs, 2 BackendConfigs created; no Ingress, no certificate; both rollouts done in 26 s; pods 1/1 Running, 0 restarts | `apply.txt` |
| Status | `NAMESPACE=claimledger-scratch deploy/gke/gke.sh status` | as above (the `url` line names the showcase's URL; the scratch copy has none) | `status.txt` |
| Smoke | `kubectl -n claimledger-scratch port-forward svc/api 8080:8080`; `python3 scripts/smoke_cloudrun.py http://localhost:8080 --expect-commit bf078c9fbe34 --out smoke.txt` | **17 requests, 0 failed checks, exit 0**; `/v1/version` names `bf078c9fbe34`, data `labels_20261209_r1@804e25533093`, model `m3-04-v0:m503_ci_20261209_48371207259` | `smoke.txt` (transcript) |
| Frontend | `kubectl -n claimledger-scratch port-forward svc/frontend 3000:3000`, browser at `http://localhost:3000` | ledger (AAPL), claim detail (AAPL capex FY2018, not fulfilled, source sentence and sec.gov link), ladder (gross margin: the documented "not available" state, ADR-0027 / ADR-0045 item 7) | `frontend_*.png` |
| Scale | `NAMESPACE=claimledger-scratch deploy/gke/gke.sh scale 2`, `kubectl ... rollout status`, `scale 1` | first try: `scale 1` was sent 1 s after `scale 2`, before the new pod left `Pending` (the script does not wait); second try with `rollout status` between: **2/2 available** (the second pod ready after about 17 s), back to 1 | `scale.txt` |
| Restart | `kubectl -n claimledger-scratch rollout restart deployment/api`; `rollout status` | `successfully rolled out` (new pod first, the old one after its `preStop`) | `restart.txt` |
| Teardown | `kubectl delete namespace claimledger-scratch`; `kubectl get namespace claimledger-scratch` | deleted; `NotFound` | `teardown.txt` |
| Showcase after | `deploy/gke/gke.sh status`; images and Deployments compared with `showcase_before.txt` | **unchanged** | `showcase_after.txt` |

Smoke checks that passed (terminal output, the transcript has the requests and responses): health with data and model version; ready;
version names the commit; 350 companies with claims; an open revenue claim found; a ledger with n and the peer rate (13 rows); a claim
links its source filing; `POST /v1/predict` gives a probability with an interval (p = 0.7971, Wilson 95 % 0.7873-0.8064, n = 6,810);
653 open revenue claims; 349 peers with the rule; calibration tables available; ladder with 3 tiers; an explanation available; a typed
claim gets the family's base rate; a malformed request gets 422 in the uniform shape; an unknown claim gets 404.

What the doc did not say, found on this run (fixed in `docs/deployment.md` section 9 in the same PR):
1. `apply` tags the images with the checked-out commit. A docs-only commit (here the branch head `eb7836b0d763`, on `main` `ef6bcec`)
   has no `api-code` or `frontend` image, so the scratch apply needs `TAG=<the showcase's tag>` as well as `BUNDLE_IMAGE`.
2. `gke.sh check` printed the bundle of a stale local `out/api_bundle` (`labels_20261130_r1-...`); `BUNDLE_IMAGE` from the live
   Deployment is what to use.
3. `gke.sh scale` returns as soon as the replica count is set; wait with `kubectl rollout status` before scaling down.

Not run by the second person: the one-time setup that creates shared resources (`apis`, `ip`, `cluster`, `identity`, `deployer`),
`build` / `push` / `build-bundle` / `push-bundle` (the scratch copy reused the showcase's images), `rollback` (a fresh Deployment has
one revision) and the cluster teardown (D10: juyuanjuyuan, 2026-12-16). Prerequisites on this machine: `kubectl` came from the
`google-cloud-cli` snap's `bin/` (added to `PATH`); `gcloud components install` does not work for a snap install.

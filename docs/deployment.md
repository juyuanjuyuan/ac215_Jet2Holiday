# Deployment: Claim Ledger on GKE (M5-01)

How the public app runs, and how to create, deploy, update, roll back, scale, debug and tear it down. Every command runs from the
repository root. The commands live in `deploy/gke/gke.sh` (run it with no argument for the list) and the manifests in `deploy/k8s/`.
Plan: `docs/plans/milestone5/01-gke-deployment-and-scaling.md`. The Cloud Run deployment of the API (M3-05) stays as it was and has its
own runbook, `deploy/cloudrun/README.md`.

**Public URL: https://8-233-109-244.sslip.io** (the frontend at `/`, the API at `/v1/...`, the contract at `/docs`). Static IP `claimledger-ip` = 8.233.109.244.

Not investment advice. A miss is not an accusation of bad faith. The app says so in its footer and in every API response's `notice`.

## 1. What is deployed

```
                      reserved global IP claimledger-ip, Google-managed certificate for <ip-with-dashes>.sslip.io
 browser ──HTTPS──>  external Application Load Balancer (GKE Ingress "claimledger", container-native, request logs on)
                          │ /                              │ /v1/*, /docs, /openapi.json
                          v                                v
                Service frontend :3000            Service api :8080
                Deployment frontend               Deployment api
                nginx + the React build           init container "bundle": copies the serving bundle into an emptyDir
                /api/* ──proxy──> api:8080        container "api": uvicorn, reads /srv/data/bundle (BUNDLE_DIR)
```

| Item | Value |
|---|---|
| Project, region | `ac215-508218`, `us-central1` (the bucket, Artifact Registry and Cloud Run are there too) |
| Cluster | `claimledger`: GKE **Autopilot**, regional, release channel `regular`; Workload Identity on (always in Autopilot) |
| Namespace | `claimledger` (the scratch copy for trials: `claimledger-scratch`, section 9) |
| Images (Artifact Registry `us-central1-docker.pkg.dev/ac215-508218/claimledger/`) | `api-code:<commit>` (the API code: `deploy/cloudrun/Dockerfile --target code`); `frontend:<commit>` (`src/frontend/Dockerfile`); `api-bundle:<label run>-<hash>` (the served data: `deploy/gke/bundle.Dockerfile`) |
| Data | the serving bundle built by `deploy/cloudrun/deploy.sh bundle` (`src/api/bundle.py`), built the same way as Cloud Run's: label store, serving tables, explanations (the weekly run's Cloud Run bundle has no explanations); held-out claims shown with predictions withheld (ADR-0025) |
| Pods | api: 0.5 vCPU, 2 GiB (a warm pod holds about 830 MiB; 1 GiB was OOM-killed under load, section 10), 1 GiB ephemeral; frontend: 0.25 vCPU, 0.5 GiB. Requests = limits (Autopilot bills the requests). One replica each, except during the scaling demonstration and the showcase |
| Probes | api: readiness `/ready` (200 only when the bundle's files are there), liveness `/health`; frontend: `/`; timeouts 5 s (api) and 3 s (frontend), not the 1 s default. The load balancer's health checks use the same paths (BackendConfig) |
| Placement | both Deployments in zone `us-central1-a` only (`deploy/k8s/overlays/showcase/zones.yaml`; section 10 says why) |
| Rollouts | `maxSurge: 1, maxUnavailable: 0`; `preStop` sleep (15 s api, 10 s frontend) and connection draining, so a stopping pod leaves the load balancer first |
| Availability | PodDisruptionBudget `minAvailable: 1` for each Deployment |
| Identity | the api pod runs as Kubernetes service account `claimledger-api`, bound by Workload Identity to `claimledger-api@ac215-508218.iam.gserviceaccount.com`, which has **no roles**: the pod reads no GCP resource (its data comes in the bundle image). M5-03.6 grants read on the model pointer when the API loads it |
| Access | public, unauthenticated, read-only (D11: ADR-0024 for MS3; the GKE default of M5-01) |

Why two API images: the code (`api-code`) changes on every merge, the data (`api-bundle`) on a data release. Keeping them apart lets
deploy on merge (M5-02.4) build and roll out the code with no bucket access, keeping the bundle image the cluster already runs. A
data release replaces only the bundle image. The Cloud Run image (`api:<commit>`) is the default target of the same Dockerfile and still
bakes the bundle in.

## 2. Decisions, cost and owner

| Decision | Value | Where decided |
|---|---|---|
| D10, the GKE line (ADR-0039) | **cap USD 50** in total for the cluster, its load balancer and its IP; **teardown after the course grades are final** (no fixed date; earlier if the spend nears the cap); owner who tears it down: **juyuanjuyuan** | the owner, 2026-12-08 (`docs/worklog/juyuanjuyuan/1208.md`); the teardown moved from Wed 2026-12-16 on 2026-12-14, so graders who open the app after the 12-15 deadline still reach it (`docs/worklog/juyuanjuyuan/1214.md`) |
| Hostname | `<ip-with-dashes>.sslip.io` on the reserved IP (no purchase; stable while the IP is kept). A bought domain can be added later as a second ManagedCertificate without downtime; avoid HSTS-preloaded TLDs (`.app`, `.dev`) | the owner, 2026-12-08 |
| Cluster type | Autopilot (no nodes to manage; per-pod billing) | plan M5-01, decisions table |
| D11 | public read-only, as ADR-0024 for MS3; re-confirmation with the TF for MS5 is recorded in STATUS when it comes | ADR-0024 |
| Billing account | since 2026-12-10 21:38 UTC the project is billed to juyuanjuyuan's "Billing Account for Education" (course credits). Before, "My Billing Account", which closed on 2026-12-10 about 18:25 UTC and stopped every service in the project (section 12). Its credit: USD 50 on 2026-12-10 (the owner, Console > Billing > Credits), against about USD 15-35 for the whole project until the teardown (the estimate above, at USD 1.7-4.1 a day, plus Artifact Registry and the weekly refresh); each day GKE runs after 2026-12-16 adds USD 1.7-4.1. The resources kept after the teardown (section 13) keep drawing on it; when the credit runs out, the account closes and the project stops again | the owner, 2026-12-10 (`docs/worklog/juyuanjuyuan/1210.md`) |

Estimate at list price (check https://cloud.google.com/kubernetes-engine/pricing before relying on it; `deploy/gke/gke.sh cost` prints
the running pods' requests and the same estimate):

| Item | Per day | Note |
|---|---|---|
| Autopilot pods, api 0.5 vCPU / 2 GiB + frontend 0.25 vCPU / 0.5 GiB | about USD 1.1 | USD 0.0445 per vCPU-hour, USD 0.0049 per GiB-hour; each extra api replica about USD 0.77/day |
| Load balancer forwarding rules (HTTP and HTTPS) | about USD 0.6 | plus USD 0.008/GB processed (negligible) |
| Cluster management fee | USD 2.40 | covered by GKE's monthly free-tier credit (USD 74.40 per billing account) when no other zonal or Autopilot cluster uses it |
| Static IP, managed certificate, Cloud Logging at this volume | about 0 | the IP is billed only while unused |

So about USD 1.7/day (USD 4.1/day without the free tier): about USD 15 (USD 36) from 2026-12-08 to 2026-12-16, and the same per day after that until the teardown. The scaling
demonstration adds cents. Above USD 50: scale both Deployments to 1, stop the scaling work, and tell the team. If the spend nears
USD 50 before the grades are final (Console > Billing > Reports), tear down early (section 11) and tell the team.

## 3. Prerequisites (once per machine)

- `gcloud`, with the kubectl auth plugin: `gcloud components install gke-gcloud-auth-plugin`.
- `kubectl` (1.30 or newer; kustomize is built in), Docker Desktop with `buildx` (`docker buildx ls` lists `linux/amd64`), `python3`, `uv`, `make`.
- A login: `gcloud auth login`, then `gcloud config set project ac215-508218`. `Reauthentication failed` means log in again.
- Roles in `ac215-508218`: Owner or Editor covers everything. Otherwise: Kubernetes Engine Admin (create the cluster) or Developer
  (deploy only), Compute Network Admin (the static IP), Artifact Registry Writer, Service Account Admin and Workload Identity Pool Admin
  (only for `identity` and `deployer`), Service Usage Admin (only for `apis`).

## 4. One-time setup

```bash
deploy/gke/gke.sh check        # read-only: login, project, APIs, bucket region, cluster, static IP and hostname, accounts, context
deploy/gke/gke.sh apis         # [SIDE EFFECT] enable container, compute, iamcredentials, sts (no-op if enabled)
deploy/gke/gke.sh ip           # [SIDE EFFECT] reserve the global static IP claimledger-ip; prints the IP and the sslip.io hostname
deploy/gke/gke.sh cluster      # [SIDE EFFECT] create the Autopilot cluster (about 10 minutes), then the kubectl context
deploy/gke/gke.sh identity     # [SIDE EFFECT] Workload Identity: claimledger/claimledger-api may act as claimledger-api@ (no roles)
deploy/gke/gke.sh deployer     # [SIDE EFFECT] the deploy identity of GitHub Actions (section 8); prints the two values deploy.yml needs
```

On a second machine where everything exists, only `deploy/gke/gke.sh credentials` (the kubectl context) and
`gcloud auth configure-docker us-central1-docker.pkg.dev` (docker push) are needed.

The hostname is in `deploy/k8s/overlays/showcase/kustomization.yaml` (the ManagedCertificate patch). If the IP is ever reserved again,
the hostname changes: update that file, commit, apply, and wait for the certificate (section 10).

## 5. Deploy

The first deploy needs a bundle image; later deploys keep the one the cluster runs unless `BUNDLE_IMAGE` says otherwise.

```bash
# data: the serving bundle (read-only on the bucket), then its image
LABEL_RUN=<run> SERVING_RUN=<serving run> SERVING_MANIFEST_SHA256=<hash> \
  EXPLANATIONS=gs://claimledger/<...>/explanations.jsonl EXPLANATIONS_SHA256=<hash> deploy/cloudrun/deploy.sh bundle
deploy/gke/gke.sh build-bundle   # api-bundle:<label run>-<sha256(bundle.json)[:12]>
deploy/gke/gke.sh push-bundle    # [SIDE EFFECT]

# code: commit first (the tag is the commit; uncommitted changes in src/api, src/frontend, docs/api or deploy are refused)
deploy/gke/gke.sh build          # api-code:<commit>, frontend:<commit> (linux/amd64)
deploy/gke/gke.sh push           # [SIDE EFFECT]
BUNDLE_IMAGE=us-central1-docker.pkg.dev/ac215-508218/claimledger/api-bundle:<tag> deploy/gke/gke.sh apply   # [SIDE EFFECT]
deploy/gke/gke.sh smoke          # scripts/smoke_cloudrun.py on the public URL; waits until /v1/version names this commit
```

`apply` renders `deploy/k8s/overlays/showcase` with this commit's images (a temporary overlay; nothing is written to the repository),
runs `kubectl apply`, and waits for both rollouts. What it does, by hand:

```bash
kubectl kustomize deploy/k8s/overlays/showcase        # what will be applied (the committed tags; apply replaces the image tags)
kubectl apply -k deploy/k8s/overlays/showcase         # the committed tags as they are
kubectl -n claimledger rollout status deployment/api --timeout 15m
kubectl -n claimledger rollout status deployment/frontend --timeout 15m
kubectl -n claimledger get deploy,svc,ingress,managedcertificate
```

Autopilot provisions capacity for new pods, so the first pods (and a scale-up) can wait one to three minutes in `Pending`.

## 6. Update

| Change | Commands |
|---|---|
| Code (API or frontend) | merge into `main`: `.github/workflows/deploy.yml` builds, pushes, applies keeping the live bundle, and smoke tests (section 8). By hand: commit; `deploy/gke/gke.sh all` |
| Data (new label run, serving run or explanations) | `deploy/cloudrun/deploy.sh bundle` with the new runs; `gke.sh build-bundle`, `push-bundle`; `BUNDLE_IMAGE=<new> gke.sh apply` |
| Manifests (`deploy/k8s/`) | commit; `deploy/gke/gke.sh apply` (same images). Not the replica counts: `apply` keeps the live ones (section 9); change them with `gke.sh scale` |
| Settings in the ConfigMap | edit `deploy/k8s/base/api.yaml`; apply; then `kubectl -n claimledger rollout restart deployment/api` (env is read at start) |

The committed tags in `deploy/k8s/overlays/showcase/kustomization.yaml` record the last manual deploy; update them in the same PR
when you deploy by hand, so `kubectl apply -k` without the script deploys the same thing (except the replica counts: plain
`kubectl apply -k` sets them back to the manifests' 1).

## 7. Roll back

```bash
deploy/gke/gke.sh history                  # the revisions of each Deployment (kubectl rollout history)
deploy/gke/gke.sh rollback api             # [SIDE EFFECT] kubectl rollout undo deployment/api, wait, print the image now served
deploy/gke/gke.sh rollback frontend
kubectl -n claimledger rollout undo deployment/api --to-revision=<n>    # a specific revision
python3 scripts/smoke_cloudrun.py "$(deploy/gke/gke.sh url)" --expect-commit <the commit of that image>
```

A rollback of `api` returns both of its images (code and bundle) to the previous revision's. The next `apply` deploys the current
commit again. Kubernetes keeps 5 revisions (`revisionHistoryLimit`).

## 8. Deploy on merge (M5-02.4, owner ewu18)

`deploy/gke/gke.sh deployer` created a keyless identity for GitHub Actions on 2026-12-08. It reuses the repository's Workload Identity
Federation pool and provider of M5-03 (`docs/ci-credentials.md`, longtimenos), which accept only this repository's tokens:

| What | Value |
|---|---|
| `workload_identity_provider` | `projects/663206877183/locations/global/workloadIdentityPools/github/providers/claimledger-repo` |
| `service_account` | `claimledger-deployer@ac215-508218.iam.gserviceaccount.com` |
| Who may use it | only workflow runs on `refs/heads/main` (merges, manual runs on main): `roles/iam.workloadIdentityUser` for `principalSet://.../workloadIdentityPools/github/attribute.ref/refs/heads/main`, as `gha-retrain`. Pull-request runs cannot |
| Its roles | `roles/container.developer` on the project (deploy to the cluster; no cluster changes, no RBAC); `roles/artifactregistry.writer` on the `claimledger` repository only. No bucket access, no JSON key |

The workflow: `.github/workflows/deploy.yml` (M5-02.4, ewu18, PR #288).

| | |
|---|---|
| When | a push to `main` (a merge) that changes `src/api`, `src/frontend`, `docs/api`, `deploy/cloudrun/Dockerfile`, `deploy/entrypoint.sh`, `deploy/k8s`, `deploy/gke/gke.sh` or the workflow; or by hand (Actions -> deploy -> Run workflow, branch `main`). Docs-only merges do not deploy. No pull-request trigger: a pull request never reaches the identity |
| One at a time | `concurrency: deploy-gke`, nothing cancelled: a second merge waits for the running deploy |
| Steps | keyless auth as `claimledger-deployer@`; `gcloud container clusters get-credentials`; `GIT_COMMIT=<merge commit> deploy/gke/gke.sh build`, `push`, `apply` (keeps the live bundle image and the live replica counts, section 9; waits for both rollouts); waits until no replaced api or frontend pod is still terminating (they answer while the load balancer drains them; run 49461316073 failed on that); `scripts/smoke_cloudrun.py https://<the overlay's hostname> --expect-commit <commit> --wait 300` (the URL comes from the ManagedCertificate patch in `deploy/k8s/overlays/showcase/kustomization.yaml`, because the deployer has no role to read the static IP) |
| On failure | if the apply or the smoke test failed: `gke.sh rollback` for each deployment whose live image is this commit's tag (one this run did not change is left alone), then the run fails. A failure before the apply (build, push) changes nothing in the cluster |
| Record | the job summary: images before and after, the bundle image, `/v1/version` |
| Data releases | not this workflow: a new label or serving run is `deploy.sh bundle`, `gke.sh build-bundle`, `push-bundle`, `BUNDLE_IMAGE=... gke.sh apply` on a machine with bucket read (section 6). The next merge keeps that bundle |
| Stop it | Actions -> deploy -> Disable workflow; or remove the deployer's `roles/iam.workloadIdentityUser` binding |
| Runs so far | every run, with log excerpts of the first and the latest: [`docs/evidence/ms5/cicd/`](evidence/ms5/cicd/README.md) (M5-02.6) |

A manual `gke.sh all` and a merge at the same time would race on the same Deployments: during a manual deploy, wait for any running
`deploy` workflow run to finish first (Actions tab), and do not merge deployable changes until the manual one is done.

## 9. Scale, and the scaling demonstration (M5-01.5)

```bash
deploy/gke/gke.sh scale 4             # [SIDE EFFECT] deployment/api to 4 replicas (the script refuses more than 6: the D10 plan)
deploy/gke/gke.sh scale 2 frontend
kubectl -n claimledger get deploy api -w
deploy/gke/gke.sh cost                # the requests now billed, and the estimate per day
```

The demonstration: `deploy/loadtest/scaling_demo.sh` sends steady load (`deploy/loadtest/load.py`, a fixed number of workers, so more
replicas show as more requests per second and lower latency), scales `api` 1 -> 4 -> 1, and writes the load rows, `kubectl` snapshots
and the scale times into `docs/evidence/ms5/scaling/<UTC time>/`; `deploy/loadtest/plot_scaling.py <dir>` draws the chart.
Result on 2026-12-08 (`docs/evidence/ms5/scaling/README.md`): 24.3 requests/s at 1 replica, 76.1 at 4, 23.9 back at 1; p50
667 -> 161 -> 493 ms; 6 errors in 24,265 requests; 35 s from `scale --replicas=4` to 4 ready, 21 s for the scale-down.
`deploy/loadtest/rollout_demo.sh <old tag>` does rollout, undo, restart and pod loss under load (0 errors in 6,662 requests,
`docs/evidence/ms5/gke/rollout_20261208/`).

Showcase (M5-06): scale `api` to 2 on Sun 2026-12-13 (`gke.sh scale 2`) and back to 1 after the showcase on Mon 2026-12-14.

A deploy keeps the scale. `gke.sh apply`, and so every deploy on merge (section 8), reads the live `.spec.replicas` of `api` and
`frontend` and writes them into the rendered kustomization (`replicas:`), so a merge during the showcase does not scale back to 1.
Without that, `kubectl apply` would set every field whose live value differs from the manifest, and the base says `replicas: 1`.
A Deployment that does not exist yet (the first deploy, a new scratch namespace) gets the manifest's 1; `KEEP_REPLICAS=0 gke.sh apply`
applies the manifests' counts on purpose. Plain `kubectl apply -k deploy/k8s/overlays/showcase` has no such step: do not use it while
scaled. Test: `tests/scripts/test_gke_apply.py` (a fake `kubectl`; no cluster).

A second person's redeploy (M5-01.6) uses the scratch overlay: the same workloads in namespace `claimledger-scratch` without the
Ingress (the static IP belongs to the showcase):

```bash
LIVE_API="$(kubectl -n claimledger get deploy api -o jsonpath='{.spec.template.spec.containers[0].image}')"
LIVE_BUNDLE="$(kubectl -n claimledger get deploy api -o jsonpath='{.spec.template.spec.initContainers[0].image}')"
OVERLAY=deploy/k8s/overlays/scratch NAMESPACE=claimledger-scratch TAG="${LIVE_API##*:}" BUNDLE_IMAGE="$LIVE_BUNDLE" \
  deploy/gke/gke.sh apply
kubectl -n claimledger-scratch port-forward svc/api 8080:8080 &        # then:
python3 scripts/smoke_cloudrun.py http://localhost:8080 --expect-commit "${LIVE_API##*:}"
kubectl -n claimledger-scratch port-forward svc/frontend 3000:3000     # http://localhost:3000
kubectl delete namespace claimledger-scratch                           # afterwards
```

`TAG` is needed because `apply` tags the images with the checked-out commit, and a commit that deploy on merge did not build (any
docs-only commit) has no `api-code` or `frontend` image. Set the bundle from the live Deployment, not from a local `out/api_bundle`
(`gke.sh check` prints the local one, which may be old). `gke.sh scale` returns as soon as the count is set: before scaling down
again, wait with `kubectl -n <namespace> rollout status deployment/api`. The run of 2026-12-11: `docs/evidence/ms5/gke/scratch_20261211/`.

## 10. Debug and monitor

| What | Command |
|---|---|
| Everything at a glance | `deploy/gke/gke.sh status` (deployments, services, ingress, certificate, PDBs, pods, images, URL) |
| A pod that does not start | `kubectl -n claimledger describe pod <pod>`; `kubectl -n claimledger logs <pod> -c bundle` (the init container prints the bundle's data version); `kubectl -n claimledger logs <pod> -c api` |
| Events | `kubectl -n claimledger get events --sort-by=.lastTimestamp` |
| The API without the load balancer | `kubectl -n claimledger port-forward svc/api 8080:8080`, then `curl localhost:8080/v1/version` |
| Request lines (the API's JSON line per request) | `deploy/gke/gke.sh logs 20`; problems only: `deploy/gke/gke.sh errors 20` |
| Load balancer health and certificate | `kubectl -n claimledger describe ingress claimledger` (backend states in the annotations); `kubectl -n claimledger describe managedcertificate claimledger-cert` (`Provisioning` -> `Active`) |
| Metrics | Cloud Console: Kubernetes Engine > Workloads (CPU, memory, restarts); Network services > Load balancing (request count, latency, 5xx per backend); `kubectl -n claimledger top pods` |

Logs Explorer query for the API's request lines:

```
resource.type="k8s_container"
resource.labels.cluster_name="claimledger"
resource.labels.namespace_name="claimledger"
resource.labels.container_name="api"
jsonPayload.message="request"
```

The load balancer's own request log: `resource.type="http_load_balancer"`.

Known behaviour:
- The managed certificate takes 15 to 60 minutes after the Ingress has the IP and the hostname resolves to it. Until it is `Active`,
  `https://` fails and `http://` works; the HTTP to HTTPS redirect is turned on after that (FrontendConfig in the showcase overlay).
  On 2026-12-08 it was Active about 15 minutes after the Ingress was created.
- A new Ingress needs about 5 to 10 minutes before the load balancer answers; 502 or 404 from Google's front end before then is normal.
- `kubectl scale` up on Autopilot can leave pods `Pending` for one to three minutes while capacity is added.
- **502 `failed_to_pick_backend` when the only reachable pod went away (found 2026-12-08, fixed).** The first rollout check had 0 errors
  for rollout, undo and restart, but 2,864 of these 502s when one of 2 api pods was deleted and when scaling 2 -> 1. The load
  balancer's request log (`resource.type="http_load_balancer" AND httpRequest.status>=500`, field `jsonPayload.statusDetails`) and
  `kubectl -n claimledger get events` showed why. Autopilot had placed the second pod in another zone. That zone's network endpoint
  group (NEG) was not attached to the backend service yet, so the pod's load-balancer readiness gate passed at once (event
  `LoadBalancerNegWithoutHealthCheck`) although the load balancer could not reach it. When the pods the load balancer could reach
  stopped, it had none. The Ingress controller also detached a zone's NEG once it had no endpoints, so the same happened later in a
  zone that had been attached before. Fix: both Deployments stay in `us-central1-a` (the NEG never goes empty, because a rollout adds
  the new pod before the old one stops), and the probes wait 5 s, because a busy 0.5-vCPU pod had failed the 1 s default readiness
  timeout and been removed. Check: `gcloud compute backend-services get-health <k8s1-...-api-8080-...> --global` lists the pod IPs
  as `HEALTHY`.
- **OOM-killed api pods (found 2026-12-08, fixed).** With 1 GiB, the first scaling run did not scale (24.0 requests/s at 1 replica,
  22.7 at 4, 105 errors): new pods met the load before their lazily loaded tables were in memory, loaded them concurrently and were
  killed (`TaskOOM` in the node log, restarts in `kubectl get pods`). A warm pod holds about 830 MiB. Now 2 GiB, and a `postStart`
  warm-up calls each heavy route once before the pod can become ready. The Cloud Run service runs with 1 GiB and concurrency 20
  (`deploy/cloudrun/deploy.sh`); load-tested the same way on 2026-12-08 it is not OOM-killed (24 workers, 0 errors in 22,078
  requests, memory at most 0.38 of 1 GiB): its bundle, from the weekly run, has no explanations, which add about 150 MiB
  (`docs/evidence/ms5/cloudrun_memory/`).
- **502 `backend_connection_closed_before_data_sent_to_client` on `POST /v1/predict` (fixed).** uvicorn closes an idle connection
  after 5 s, the load balancer keeps backend connections for 600 s and retries GETs but not POSTs. On GKE the api runs with
  `--timeout-keep-alive 620` (`args` in `deploy/k8s/base/api.yaml`; the image's own command is unchanged for Cloud Run).
- HTTP redirects to HTTPS (301) since the certificate became Active (FrontendConfig in the showcase overlay).
- A rollback leaves both versions answering for up to about 45 s: the old pods keep serving during their `preStop` sleep and the
  load balancer's connection draining. `deploy/loadtest/rollout_demo.sh` waits for 10 answers in a row from the expected commit.

## 11. Teardown (D10: after the course grades are final, owner juyuanjuyuan)

When: after the course grades are final, or earlier if the spend nears the USD 50 cap (section 2). In the same PR that records the
teardown: stop deploy on merge from targeting GKE (`deploy.yml` would fail at `get-credentials` once the cluster is gone), and
replace the teardown date in `deploy/gke/gke.sh` (comments, the `teardown` message and the static IP's `teardown=` label still say
2026-12-16; that file is in the `deploy.yml` path filter, so it was not edited on 2026-12-14).

`deploy/gke/gke.sh teardown` prints the commands; it runs nothing. In order: delete the namespace (the load balancer, its NEGs and the
certificate go with the Ingress), delete the cluster, release the static IP, remove the Workload Identity binding, and, once deploy on
merge no longer targets GKE, the deploy identity (role binding, service account, pool). Images in Artifact Registry stay unless the
owner deletes them. M5-08.9 lists every cloud resource of the project with its owner and date.

## 12. Records

- Deploy evidence (`docs/evidence/ms5/gke/`): `status_fbab111ebf00.txt` (kubectl, `/v1/version`, redirect, certificate),
  `smoke_112031811904.txt` and `smoke_fbab111ebf00.txt` (17/17 each), `rollout_20261208/` (rollout, undo, restart, pod loss),
  `keepalive_check_fbab111ebf00/`, `explanations_labels_20261207_r1.md` (M5-01.8 counts).
- Redeploy for contract 1.5.0 (ADR-0051, 2026-12-08, PR #282): `status_36b84a3cc1b1.txt`, `smoke_36b84a3cc1b1.txt` (16/16 on the second
  run; the first ran while the old pod drained); the live chart: `docs/evidence/ms5/probability_history/live_*.jpg`.
- Data redeploy of the weekly refresh of 2026-12-09 (`serving_20261209_r1`, M5-03 promoted predictor; 2026-12-10 01:07 UTC, PR #291) on
  code `3578e2075278` (the first `deploy.yml` run, #288): `status_3578e2075278.txt`, `smoke_3578e2075278.txt` (16/16),
  `explanations_labels_20261209_r1.md` (LLM text for 15,840 claims, template for 1,066).
- Data redeploy with the regenerated explanations `explain_20261211_r1` (M5-01.8, 2026-12-12 17:45 UTC, `scripts/explain_refresh.sh deploy`)
  on code `a0848fe5721a`: `status_explain_explain_20261211_r1.txt`, `smoke_explain_explain_20261211_r1.txt` (17/17),
  `explanations_labels_20261209_r1_explain_20261211_r1.md` (LLM text for 16,460 claims, template for 446 held-out claims).
- Billing outage, 2026-12-10 (`docs/worklog/juyuanjuyuan/1210.md`):
  - About 18:25 UTC: the project's billing account ("My Billing Account") closed. The last GKE log line is at 18:24:33 UTC, and the
    project was created 2026-09-10 18:25:58 UTC, so this is most likely the end of a 90-day free trial.
  - Every billed service stopped. GKE: the load balancer reset TLS and the control plane refused connections. Cloud Run: 503. The
    container and compute APIs answered 403 "requires billing to be enabled".
  - 21:15 UTC: deploy run 48649199277 (the merge of #300) failed on that 403 at `get-credentials`, before touching the cluster.
  - 21:38 UTC: juyuanjuyuan linked the project to the "Billing Account for Education" (section 2). By 21:42 both URLs answered. The
    cluster went from RECONCILING to RUNNING; the static IP, certificate, Deployments and bundle were kept.
  - 21:44 UTC: the re-run of 48649199277 (attempt 2) succeeded on `bf078c9fbe34`. Its apply logged "replicas: kept live api=1
    frontend=1" (#300 working on the cluster), and its smoke test passed 17/17.
  - Cloud Run answered 503 again from 21:46 to 21:54 UTC, then passed 17/17.
  - Evidence: `status_bf078c9fbe34.txt`, `smoke_bf078c9fbe34.txt` (17/17), `smoke_cloudrun_after_billing_20261210.txt`.
- Scaling evidence: `docs/evidence/ms5/scaling/README.md` (table, chart, run 1 with the OOM).
- Work log: `docs/worklog/juyuanjuyuan/1208.md`, `1209.md`, `1210.md`.
- Second-person redeploy (M5-01.6): ewu18, 2026-12-12 04:35-04:50 UTC, into `claimledger-scratch` from this document on his own
  machine: apply, status, smoke 17/17 through port-forward, frontend, scale 1 -> 2 -> 1, restart, namespace deleted, showcase unchanged
  (`docs/evidence/ms5/gke/scratch_20261211/README.md`, `docs/worklog/ewu18/1211.md`, PR #313).

## 13. Every cloud resource, owner and removal (M5-08.9)

Listed read-only on 2026-12-09 (`gcloud ... list` in project `ac215-508218`). Nothing here is run by this document; deleting is the
owner's call (AGENTS.md section 6), and the bucket stays.

| Resource | Owner | Cost while it exists (list price) | Remove after | Command (owner runs it) |
|---|---|---|---|---|
| GKE cluster `claimledger` (us-central1), its Ingress, certificate and static IP `claimledger-ip` | juyuanjuyuan | section 2 (about USD 1.7/day) | grades final (D10) | `deploy/gke/gke.sh teardown` (prints the commands, section 11) |
| Cloud Run service `claimledger-api` (us-central1, min instances 0, 1 GiB) | longtimenos (weekly release target) | none when idle | grades final | `gcloud run services delete claimledger-api --region us-central1` |
| Cloud Scheduler job `claimledger-refresh` (Mondays 08:00 UTC) and 12 instance templates `claimledger-refresh-*` | longtimenos | each weekly run: one VM that deletes itself, and up to USD 30 of LLM use (cap) | grades final; pause it first if the weekly run must stop earlier | `gcloud scheduler jobs pause claimledger-refresh --location=us-central1`, then `... delete`; `gcloud compute instance-templates delete <name>` |
| Secret Manager `sec-user-agent`, `claude-code-oauth-token` | longtimenos | cents per month | with the scheduler job | `gcloud secrets delete <name>` (revoke the Claude token in the account too) |
| Artifact Registry `claimledger` (Docker, 77.5 GB) | team | about USD 7.75/month (USD 0.10/GB-month) | grades final; old tags earlier | `gcloud artifacts docker images delete ...` per tag, or delete the repository |
| Vertex AI pipeline runs and artifacts (pipeline root under `gs://claimledger/runs/vertex_pipelines/`) | longtimenos (M5-03) | none at rest beyond the bucket | keep (records) | - |
| Workload identity pool `github`, service accounts `claimledger-deployer`, `gha-eval`, `gha-retrain`, `claimledger-refresh`, `claimledger-api`, `llm-service-account` | juyuanjuyuan (`claimledger-deployer`, `claimledger-api`, `llm-service-account`), longtimenos (`gha-*`, `claimledger-refresh`). Cloud Audit Logs (`CreateServiceAccount`, read 2026-12-09): juyuanjuyuan's account created `llm-service-account` on 2026-09-17 and `claimledger-api` on 2026-11-03; no code in the repository uses `llm-service-account` | none | with the workflows that use them | `gcloud iam service-accounts delete <email>`; the pool after the last one |
| W&B project `claimledger` (entity `emilyliu-harvard-university`) | emilyyyliuu | none | keep | - |
| Bucket `gs://claimledger` | team | storage | keep (write-once record of the project) | - |

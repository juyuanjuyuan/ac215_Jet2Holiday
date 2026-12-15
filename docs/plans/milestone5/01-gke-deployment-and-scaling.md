---
title: Deploy the application on GKE, document the commands, and demonstrate manual scaling
plan_id: M5-01
milestone: 5
stage: mlops
status: in-progress
owner: juyuanjuyuan
reviewers: []
internal_due: 2026-12-09
depends_on: [M4-07, M4-09]
course_reqs: [C5.1]
proposal_refs: ["team proposal MS5: Google Kubernetes Engine", "detailed proposal: services containerized and deployed on Kubernetes (GKE) with CI/CD"]
created: 2026-10-08
updated: 2026-12-14
---

# M5-01 GKE deployment and scaling

> Part of Milestone 5 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal

The API and the frontend run on a GKE cluster from images in Artifact Registry, behind a public URL, with health checks and resource limits; `docs/deployment.md` lets another person redeploy from scratch; a scaling demonstration (replica counts up and down under load) is recorded with commands, screenshots and logs.

## Requirement trace

- C5.1: deploy to a Kubernetes cluster; demonstrate basic scaling by manually increasing and decreasing load such as scaling replica counts; document the commands with screenshots or logs.
- C5.8 (showcase) needs a public URL on GCP or AWS. `skills/4-service-and-deploy.md` 4.3: creating or resizing cloud resources (Cloud Run, GKE, Vertex, buckets) is a **[SIDE EFFECT]** and an ask-first; deploy on merge only from `main`.

## Current state (as of 2026-12-12)

- **Live: https://8-233-109-244.sslip.io** (frontend at `/`, API at `/v1`, contract at `/docs`) on the GKE Autopilot cluster `claimledger` (`ac215-508218`, `us-central1`), namespace `claimledger`, behind a Google-managed certificate on the reserved IP `claimledger-ip` (8.233.109.244). Runbook: `docs/deployment.md`; commands: `deploy/gke/gke.sh`; manifests: `deploy/k8s/`. The Cloud Run API (M3-05) still runs and the weekly refresh (M5-04.9) still releases to it; it is the fallback.
- Two API images: `api-code:<commit>` (the code) and `api-bundle:<label run>-<hash>` (the data, copied by an init container), so deploy on merge needs no bucket access. Served data (since 2026-12-12 17:45 UTC, bundle `labels_20261209_r1-ccc5650f5c3b`): the weekly refresh of 2026-12-09 (`labels_20261209_r1`, `serving_20261209_r1`), whose predictor is M5-03's promoted `m3-04-v0:m503_ci_20261209_48371207259` (the same as Cloud Run), with the regenerated explanations `explain_20261211_r1` (M5-01.8); the code is redeployed on every merge to `main` by `deploy.yml` (M5-02.4), which keeps the live bundle.
- D10 GKE line item: USD 50, owner juyuanjuyuan (decided 2026-12-08); teardown after the course grades are final, earlier if the spend nears the cap (set 2026-12-14). D11 for MS5: public read-only stays the default (ADR-0024); the TF's re-confirmation is not recorded yet.
- Hand-offs: deploy identity `claimledger-deployer` for M5-02.4 (ewu18; `docs/deployment.md` section 8); the URL for M5-06 and M5-07; `docs/deployment.md` for M5-08.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M5-01.1 | Decide cluster type and region (suggested: Autopilot, same region as the bucket and Artifact Registry), the cost estimate and the teardown date; create the cluster with Workload Identity; a namespace per environment (`claimledger`); record who owns it | `deploy/gke/create_cluster.sh`, section in `docs/deployment.md` | **[SIDE EFFECT]** creates a cluster, ongoing spend; D10 (ADR-0039): the GKE cap and teardown date are set here, before the cluster is created; smallest configuration; shut down after the showcase by the named owner | done 2026-12-08: Autopilot `claimledger`, us-central1, Workload Identity; D10 USD 50, owner juyuanjuyuan, teardown after the course grades are final (set 2026-12-14); `deploy/gke/gke.sh cluster` (no separate create_cluster.sh); [entry](../../worklog/juyuanjuyuan/1208.md), PR #279 |
| M5-01.2 | Kustomize manifests under `deploy/k8s/base` and `deploy/k8s/overlays/{showcase}`: Deployments for api and frontend, Services, an Ingress with a reserved static IP, ConfigMap (non-secret config: data version, model pointer location), a ServiceAccount bound to a GCP service account that can read only the serving prefixes, resource requests / limits, readiness (`/ready`) and liveness (`/health`) probes, a PodDisruptionBudget, rolling-update settings | `deploy/k8s/` | none until applied | done 2026-12-08: `deploy/k8s/base`, `overlays/showcase`, `overlays/scratch`; the api reads no bucket prefix yet (its Workload Identity account has no roles; M5-03.6 grants the pointer read); probes 5 s, api 2 GiB, pods kept in us-central1-a (`docs/deployment.md` section 10) |
| M5-01.3 | Deploy from images tagged with the commit; document and run: `kubectl apply -k`, `kubectl rollout status`, `kubectl rollout undo`, logs, port-forward for debugging | commands in `docs/deployment.md` | **[SIDE EFFECT]** workloads on the cluster | done 2026-12-08: `api-code`/`frontend:<commit>`; rollout, undo, forward, restart, pod deletion at 2 replicas under load with 0 errors in 6,662 requests (`docs/evidence/ms5/gke/rollout_20261208/`); smoke 17/17 over HTTPS (`docs/evidence/ms5/gke/smoke_112031811904.txt`) |
| M5-01.4 | Public URL and TLS, working by 2026-12-08: reserved global static IP, a hostname (chosen by 2026-12-07), Google-managed certificate; fall back to plain HTTP on the IP only if certificates fail, and then keep a Cloud Run mirror with HTTPS for the QR code (the M3-05 service) | working URL, notes on what failed | **[SIDE EFFECT]** static IP, DNS or hostname, certificate | done 2026-12-08: https://8-233-109-244.sslip.io, certificate Active about 15 minutes after the Ingress was created; no fallback needed |
| M5-01.5 | Scaling demonstration: with a load generator (k6 or hey, script committed in `deploy/loadtest/`) run steady traffic; `kubectl scale deployment/api --replicas=1`, then 4, then 1; capture pods, request rate, latency and error rate at each step; logs and screenshots with timestamps; a short table of what scaled and what did not | `docs/evidence/ms5/scaling/` | load against our own service, small spend | done 2026-12-08: `deploy/loadtest/load.py` (standard library; no k6 or hey needed) and `scaling_demo.sh`; 1 -> 4 -> 1 under 24 workers over HTTPS: 24.3 -> 76.1 -> 23.9 requests/s, p50 667 -> 161 -> 493 ms, 6 errors in 24,265; run 1 (1 GiB, OOM, did not scale) kept; table and chart in `docs/evidence/ms5/scaling/README.md` |
| M5-01.6 | `docs/deployment.md`: prerequisites, one-time setup, deploy, update, rollback, scale, debug, teardown; each command was executed by a second person | doc + that person's record | none | done ([`docs/worklog/ewu18/1211.md`](../../worklog/ewu18/1211.md), PR #313): `docs/deployment.md` written; its setup, deploy, update, rollback and scale commands run in juyuanjuyuan's sessions (cluster teardown not run; D10: after the course grades are final); the second person, ewu18, deployed the live images to `claimledger-scratch` from the document on his own machine on 2026-12-11: check, credentials, apply, status, smoke 17/17 through port-forward, frontend, scale 1 -> 2 -> 1, restart, namespace deleted, showcase unchanged ([`docs/evidence/ms5/gke/scratch_20261211/`](../../evidence/ms5/gke/scratch_20261211/README.md)); not run by him: the one-time setup of shared resources, build and push, rollback; three gaps found and fixed in section 9 (`TAG` for a commit without images, the bundle from the live Deployment, wait after `scale`) |
| M5-01.7 | Stretch: a HorizontalPodAutoscaler on CPU or request rate with a short demonstration | manifest + evidence | none | cut 2026-12-11 (juyuanjuyuan, M5-01 owner): not built, not demonstrated. C5.1 asks for manual scaling, done in M5-01.5; the code freeze from 2026-12-10 (M5-08.8) admits fixes only; since 2026-12-10 the whole project runs on the USD 50 education credit (`docs/deployment.md` section 2); and an HPA would own the replica counts that `gke.sh apply` now keeps (PR #300), so the showcase scale-up stays manual (`gke.sh scale 2`, M5-06.5). [Entry](../../worklog/juyuanjuyuan/1211.md) "M5-01.7 (HPA, stretch) cut" |
| M5-01.8 | Serve M4-10's cached LLM explanations in the deployed app (moved from M4-05.9 on 2026-12-03): build the bundle with `EXPLANATIONS` (`bundle.py --explanations`) on the serving bundle being deployed (the final one on the cut-off label run of M5-04, 2026-12-07) and count the explanations the API serves against those that fall back to the template (its match rule: `p_fulfilled` to 4 decimals, `source`, `as_of`); paranxia919 regenerates the stale ones with `src/explain` (`run.py batch` resumes); deploy, smoke; the weekly run passes `EXPLANATIONS` (M5-04) so a weekly release keeps them | bundle counts, deploy evidence | deploy (Cloud Run or GKE) | in-progress: explanations regenerated by paranxia919 (`explain_20261211_r1`: 16,460 of 16,460 `llm`, the 603 dynamic claims included) and deployed on GKE 2026-12-12 17:45 UTC (bundle `labels_20261209_r1-ccc5650f5c3b` on code `a0848fe5721a`, smoke 17/17): the API serves the LLM text for 16,460 claims (97.4%) and the template for 446, all held-out claims (issued from 2025-01-01, verdict `indeterminate`) that `src/explain` refuses to read (AGENTS.md section 5) (`docs/evidence/ms5/gke/explanations_labels_20261209_r1_explain_20261211_r1.md`, [entry](../../worklog/paranxia919/1212.md), PR #318). Open: the weekly run does not pass `EXPLANATIONS` yet (M5-04), so Cloud Run serves no explanations and GKE keeps them only through a manual data redeploy (`docs/deployment.md` section 6) |

M5-01.2/.3 deploy the trained outcome predictor in the API and read versioned serving snapshots of structured claims/actuals. Extraction is offline LLM few-shot preprocessing; serving loads the outcome artifact and published data snapshots. M5-01.5 load-tests ledger reads and numerical predictor calls using cached claims, with no paid LLM call per request. Record predictor/data/extraction versions in deployment and smoke evidence.

## Acceptance

- `kubectl get deploy,svc,ingress -n claimledger` shows the workloads ready; the public URL returns `/v1/health` and the frontend; `/v1/version` returns the deployed commit.
- The scaling evidence shows replica counts changing and the service staying available (or any failure, honestly).
- A second person redeployed to a scratch namespace from `docs/deployment.md` alone.
- Restarting a pod keeps the service up (probes work); a rollout and an undo were both executed once.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | The project can create a GKE cluster within quota and budget | `gcloud container clusters create-auto --dry-run` equivalent / console quotas; ask the billing owner |
| 2 | Google-managed certificates work with our hostname choice | test by 2026-12-08 with the real hostname |
| 3 | The images from M4 start with the Kubernetes probes unchanged | run locally with the same probe paths |
| 4 | Workload Identity can give read access to the serving prefixes only | IAM policy review |
| 5 | A domain name or a free wildcard DNS service is acceptable for the showcase | M5-06 |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| Cluster type | Autopilot; Standard zonal | Autopilot | simpler operations, per-pod billing |
| Hostname | own domain; wildcard DNS on the IP (sslip.io, nip.io); raw IP | decided 2026-12-08 by the owner: `8-233-109-244.sslip.io` on the reserved IP `claimledger-ip`; a bought domain (not an HSTS-preloaded TLD such as .app, .dev) can be added later as a second certificate | the QR code must point at a stable HTTPS URL; a Google-managed certificate needs a hostname, not an IP |
| Ingress | GKE managed Ingress; Gateway API | managed Ingress | fewer moving parts |
| Where model files come from | baked in the image; read from GCS by pointer (M5-03) | pointer (M5-03) | pod restart picks up a promoted model |

## Risks and fallbacks

- Cluster creation or certificate issuance fails late: the cluster is created on 12-07 and the certificate tested by 12-08; if either fails, Cloud Run serves the showcase (the M3-05 API service, plus a service for the frontend image) while the Kubernetes deployment is shown separately (the course requires the Kubernetes deployment for the repository grade, not for the booth URL; the booth requires a public URL on GCP or AWS).
- Cost overrun: set Autopilot minimum replica counts low and tear the cluster down as planned in M5-08.9.
- Quotas on external IPs or CPUs: check on day one.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-11-07 | juyuanjuyuan (M3-05 owner; agent session) | follow | D11 decided for MS3 (ADR-0024: public, unauthenticated, read-only, accepted by the TF). Current state notes that the GKE deployment keeps public read-only as its default, to be re-confirmed with the TF at the 11-17 MS5 audit. Owner, status, dates and dependencies unchanged. |
| 2026-11-12 | longtimenos (team decisions; agent session) | follow | D10 GKE line decided (ADR-0039): M5-01.1 sets the cap and the teardown date before creating the cluster. Owner, status, dates and dependencies unchanged. |
| 2026-12-03 | ewu18 (M4-05 owner; agent session) | follow | Added M5-01.8 (owner ewu18): M4-05.9's deploy of M4-10's explanations, moved from MS4. Header unchanged (status, owner, dates, dependencies), so no index or roadmap row changes. |
| 2026-12-06 | juyuanjuyuan (team plan for MS5; agent session) | modify | Course page fetched 2026-12-06: showcase Mon 2026-12-14, due Tue 2026-12-15. Owner juyuanjuyuan (was TBD), including M5-01.8 (was ewu18); internal due 2026-12-09 (was 2026-12-04). Current state, M5-01.4, assumption 2, the hostname decision and the first risk replaced in place for the new dates; hand-offs to M5-02, M5-06, M5-07 and M5-08 listed. Index and roadmap rows synced. |
| 2026-12-08 | juyuanjuyuan (M5-01 owner; agent session) | follow | Status `in-progress`; current state replaced for the live deployment; hostname decision recorded (`8-233-109-244.sslip.io`); M5-01.1-.5 `done`, .6 and .8 `in-progress` (second-person redeploy; regeneration of stale explanations and the weekly `EXPLANATIONS`), .7 `todo` (stretch). M5-01.1's output is `deploy/gke/gke.sh cluster`, not a separate `create_cluster.sh`. D10 GKE line item set (roadmap register). Index and roadmap rows synced. |
| 2026-12-10 | juyuanjuyuan (M5-01 owner; agent session) | follow | Current state, M5-01.6 and M5-01.8 replaced in place for the data redeploy of `serving_20261209_r1` (PR #291) and the first two deploy-on-merge runs; .6 and .8 stay `in-progress` (second-person redeploy; regeneration of 1,066 explanations, weekly `EXPLANATIONS`). Header unchanged except `updated`, so no index or roadmap row changes. |
| 2026-12-11 | juyuanjuyuan (M5-01 owner; agent session) | modify | M5-01.7 (HPA, stretch) `cut` with its reason (manual scaling is C5.1 and is done in M5-01.5; code freeze; the education credit; `gke.sh apply` keeps live replica counts). Plan status stays `in-progress` (.6 and .8 open); owner, dates, dependencies and course requirements unchanged, so the index and roadmap rows keep their values; their stretch tiers say the HPA is cut. |
| 2026-12-11 | ewu18 (second person for M5-01.6; agent session) | follow | M5-01.6 `done`: scratch redeploy from `docs/deployment.md` by ewu18 (evidence `docs/evidence/ms5/gke/scratch_20261211/`, PR #313); `docs/deployment.md` section 9 and 12 updated for what the run found. Plan status stays `in-progress` (M5-01.8 open), so the index and roadmap rows are unchanged. |
| 2026-12-12 | paranxia919 (M5-01.8 regeneration; agent session) | follow | Current state and M5-01.8 replaced in place for the redeploy with `explain_20261211_r1` (16,460 LLM explanations served, template only for 446 held-out claims); .8 stays `in-progress` (weekly `EXPLANATIONS`). Header unchanged except `updated`, so no index or roadmap row changes. |
| 2026-12-14 | juyuanjuyuan (M5-01 owner; agent session) | modify | D10 GKE line: teardown after the course grades are final instead of Wed 2026-12-16, so graders who open the app after the 12-15 deadline still reach it; earlier if the spend nears the USD 50 cap. Cap and owner unchanged; Current state replaced in place. `docs/deployment.md`, README, STATUS, the MS5 index and the roadmap synced ([entry](../../worklog/juyuanjuyuan/1214.md)). Status, owner and dates of the plan unchanged. |

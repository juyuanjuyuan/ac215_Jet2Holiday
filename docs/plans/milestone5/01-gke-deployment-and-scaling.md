---
title: Deploy the application on GKE, document the commands, and demonstrate manual scaling
plan_id: M5-01
milestone: 5
stage: mlops
status: proposed
owner: TBD
reviewers: []
internal_due: 2026-12-04
depends_on: [M4-07, M4-09]
course_reqs: [C5.1]
proposal_refs: ["team proposal MS5: Google Kubernetes Engine", "detailed proposal: services containerized and deployed on Kubernetes (GKE) with CI/CD"]
created: 2026-10-08
updated: 2026-12-03
---

# M5-01 GKE deployment and scaling

> Part of Milestone 5 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal

The API and the frontend run on a GKE cluster from images in Artifact Registry, behind a public URL, with health checks and resource limits; `docs/deployment.md` lets another person redeploy from scratch; a scaling demonstration (replica counts up and down under load) is recorded with commands, screenshots and logs.

## Requirement trace

- C5.1: deploy to a Kubernetes cluster; demonstrate basic scaling by manually increasing and decreasing load such as scaling replica counts; document the commands with screenshots or logs.
- C5.8 (showcase) needs a public URL on GCP or AWS. `skills/4-service-and-deploy.md` 4.3: creating or resizing cloud resources (Cloud Run, GKE, Vertex, buckets) is a **[SIDE EFFECT]** and an ask-first; deploy on merge only from `main`.

## Current state (as of 2026-10-08)

- No cluster, no manifests, no Kubernetes knowledge recorded. MS3 deploys the same API on Cloud Run (M3-05); MS4 produces the frontend image and the compose stack. The proposals disagree on serving (decision D11); the course sequence (Cloud Run in MS3, Kubernetes in MS5) resolves it in favour of both. Authentication: for MS3 the TF accepted a public, unauthenticated read-only API (ADR-0024, 2026-11-07). That answer covers MS3 only, so public read-only is this plan's default and is re-confirmed with the TF at the MS5 audit on 11-17.
- Cost and quota: unknown; GKE Autopilot bills per pod resource request, Standard bills per node.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M5-01.1 | Decide cluster type and region (suggested: Autopilot, same region as the bucket and Artifact Registry), the cost estimate and the teardown date; create the cluster with Workload Identity; a namespace per environment (`claimledger`); record who owns it | `deploy/gke/create_cluster.sh`, section in `docs/deployment.md` | **[SIDE EFFECT]** creates a cluster, ongoing spend; D10 (ADR-0039): the GKE cap and teardown date are set here, before the cluster is created; smallest configuration; shut down after the showcase by the named owner | todo |
| M5-01.2 | Kustomize manifests under `deploy/k8s/base` and `deploy/k8s/overlays/{showcase}`: Deployments for api and frontend, Services, an Ingress with a reserved static IP, ConfigMap (non-secret config: data version, model pointer location), a ServiceAccount bound to a GCP service account that can read only the serving prefixes, resource requests / limits, readiness (`/ready`) and liveness (`/health`) probes, a PodDisruptionBudget, rolling-update settings | `deploy/k8s/` | none until applied | todo |
| M5-01.3 | Deploy from images tagged with the commit; document and run: `kubectl apply -k`, `kubectl rollout status`, `kubectl rollout undo`, logs, port-forward for debugging | commands in `docs/deployment.md` | **[SIDE EFFECT]** workloads on the cluster | todo |
| M5-01.4 | Public URL and TLS, tested early (2026-12-02): reserved IP, a hostname, Google-managed certificate; fall back to plain HTTP on the IP only if certificates fail, and then keep a Cloud Run mirror with HTTPS for the QR code (the M3-05 service) | working URL, notes on what failed | **[SIDE EFFECT]** static IP, DNS or hostname, certificate | todo |
| M5-01.5 | Scaling demonstration: with a load generator (k6 or hey, script committed in `deploy/loadtest/`) run steady traffic; `kubectl scale deployment/api --replicas=1`, then 4, then 1; capture pods, request rate, latency and error rate at each step; logs and screenshots with timestamps; a short table of what scaled and what did not | `docs/evidence/ms5/scaling/` | load against our own service, small spend | todo |
| M5-01.6 | `docs/deployment.md`: prerequisites, one-time setup, deploy, update, rollback, scale, debug, teardown; each command was executed by a second person | doc + that person's record | none | todo |
| M5-01.7 | Stretch: a HorizontalPodAutoscaler on CPU or request rate with a short demonstration | manifest + evidence | none | todo |
| M5-01.8 | Serve M4-10's cached LLM explanations in the deployed app (moved from M4-05.9 on 2026-12-03; owner ewu18): build the bundle with `EXPLANATIONS` (`bundle.py --explanations`) on the serving bundle being deployed and count the explanations the API serves against those that fall back to the template (its match rule: `p_fulfilled` to 4 decimals, `source`, `as_of`); paranxia919 regenerates the stale ones with `src/explain` (`run.py batch` resumes); deploy, smoke; the weekly run passes `EXPLANATIONS` (M5-04) so a weekly release keeps them | bundle counts, deploy evidence | deploy (Cloud Run or GKE) | todo |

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
| 2 | Google-managed certificates work with our hostname choice | test on 2026-12-02 with the real hostname |
| 3 | The images from M4 start with the Kubernetes probes unchanged | run locally with the same probe paths |
| 4 | Workload Identity can give read access to the serving prefixes only | IAM policy review |
| 5 | A domain name or a free wildcard DNS service is acceptable for the showcase | M5-06 |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| Cluster type | Autopilot; Standard zonal | Autopilot | simpler operations, per-pod billing |
| Hostname | own domain; wildcard DNS on the IP; raw IP | decide by 12-02 after the certificate test | the QR code must point at a stable HTTPS URL |
| Ingress | GKE managed Ingress; Gateway API | managed Ingress | fewer moving parts |
| Where model files come from | baked in the image; read from GCS by pointer (M5-03) | pointer (M5-03) | pod restart picks up a promoted model |

## Risks and fallbacks

- Cluster creation or certificate issuance fails late: start the cluster on 11-17 if MS4 is on track; otherwise the Cloud Run service from M3-05 serves the showcase while the Kubernetes deployment is shown separately (the course requires the Kubernetes deployment for the repository grade, not for the booth URL; the booth requires a public URL on GCP or AWS).
- Cost overrun: set Autopilot minimum replica counts low and tear the cluster down as planned in M5-08.9.
- Quotas on external IPs or CPUs: check on day one.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-11-07 | juyuanjuyuan (M3-05 owner; agent session) | follow | D11 decided for MS3 (ADR-0024: public, unauthenticated, read-only, accepted by the TF). Current state notes that the GKE deployment keeps public read-only as its default, to be re-confirmed with the TF at the 11-17 MS5 audit. Owner, status, dates and dependencies unchanged. |
| 2026-11-12 | longtimenos (team decisions; agent session) | follow | D10 GKE line decided (ADR-0039): M5-01.1 sets the cap and the teardown date before creating the cluster. Owner, status, dates and dependencies unchanged. |
| 2026-12-03 | ewu18 (M4-05 owner; agent session) | follow | Added M5-01.8 (owner ewu18): M4-05.9's deploy of M4-10's explanations, moved from MS4. Header unchanged (status, owner, dates, dependencies), so no index or roadmap row changes. |
| | | | |

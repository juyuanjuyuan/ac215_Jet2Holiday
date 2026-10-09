---
name: service-and-deploy
description: Rules for the API, frontend, containers, CI/CD and Cloud Run / GKE deployment, plus a release gate adapted for Claim Ledger.
---

# 4. Service and deploy

Applies to `src/api` and the frontend (both not created yet), Dockerfiles, GitHub Actions, and deployment. Milestone targets from the
proposals: containerized pipeline and app skeleton (MS2), prediction API on Cloud Run with logging (MS3), React frontend and CI with at least 50% test coverage (MS4), GKE with CI/CD on merge, at least 70% coverage, scheduled retraining (MS5).
Tooling choices the proposals disagree on need an ADR first (`docs/requirements/README.md`).

## 4.1 API

- Read-only over published results. Every response carries the data version (processed run id), model version, and for each verdict a link to the source filing and sentence.
- Never return a single company-level score. Return company x metric family x horizon with the peer base rate, sample size and an uncertainty range.
- Open claims return the conformal interval, the asserted threshold, the implied probability, or an explicit "insufficient support".
- Unscorable claims are returned as unscorable with the reason (non-GAAP, no checkable outcome), not dropped.
- One response shape for list and detail of the same resource. Error format is uniform. Dynamic GET endpoints are not cacheable by default.
- Config through environment variables; a `/health` endpoint; structured logs; no secrets or full filing text in logs.

## 4.2 Frontend

Five screens, each answering one question: company ledger, claim detail, live claim, calibration, resolvability ladder.
Every screen has loading, empty and error states. The wording rules from AGENTS.md section 5 apply: not investment advice, a miss is not bad faith, sample sizes visible, source text one click away.

## 4.3 Containers and CI/CD

- One Dockerfile per deployable, built from the repo root, `uv sync --frozen`, credentials injected at run time.
- GitHub Actions: `worklog-check` already exists (`.github/workflows/worklog-check.yml`). Add test, lint and image-build jobs per stage; a job must not need GCS access unless it uses a CI-specific, least-privilege identity. Ask before creating that identity.
- Coverage thresholds rise with the milestones above; do not lower a threshold to merge.
- Deploy on merge (MS5) only from `main`. Scheduled retraining ships a new model only if it beats the current one on the development protocol, never on the held-out test.
- Creating or resizing cloud resources (Cloud Run, GKE, Vertex, buckets) is **[SIDE EFFECT]** and an "ask first".

## 4.4 Release gate (adapted)

A build is "released" only if all four hold. Otherwise STATUS says `not released` and why.

- **A. Source:** docs match code; contracts and schemas checked; no secrets in git or logs.
- **B. Build:** images build from a clean checkout; tests green with skipped counts reported; image tag recorded.
- **C. Cold run:** started in a clean container or machine with only documented inputs; `/health` OK; the demo path (ledger, a red claim, an open claim, calibration, resolvability) works; restart keeps state; no uncaught errors in logs.
- **D. Users:** limitations and disclaimers visible; data and model versions shown; known gaps listed in STATUS.

State plainly what was not run. "Dockerfile written" is not "image built", and "built" is not "cold-run".

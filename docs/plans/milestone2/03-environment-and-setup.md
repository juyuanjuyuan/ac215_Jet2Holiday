---
title: Reproducible environments, a Docker host, team access and the GPU quota request
plan_id: M2-03
milestone: 2
stage: infra
status: proposed
owner: TBD
reviewers: []
internal_due: 2026-10-12
depends_on: []
course_reqs: [C2.1]
proposal_refs: ["team proposal Scope Check: request GPU quota; set up open and closed source model access"]
created: 2026-10-08
updated: 2026-10-08
---

# M2-03 Environment and setup

> Part of Milestone 2 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal
Anyone on the team can set up the repo from `docs/setup.md` and reach `make run`; at least one real Docker host exists (a teammate's Docker Desktop and/or a small GCE VM); a screenshot of the running instances exists; the GPU quota request for MS3 is filed because it has lead time.

## Requirement trace
- C2.1: virtual machines/environments to support containers; clear setup documentation; screenshot of running instances (cloud or local).
- Project: the Scope Check item "request GPU quota" in the team proposal; `AGENTS.md` section 3 (credentials stay on your machine; bucket access is granted per Google account).

## Current state (as of 2026-10-08)
- Owner's machine: `uv` and `gcloud` installed; Docker and `gh` are not (checked 2026-10-08). Bucket read access is granted per Google account by the bucket owner (AGENTS.md section 3); which accounts have it is not recorded in the repo.
- Nothing has been built in a container. No VM exists in the repo's records. No GPU quota request is recorded anywhere in the repo.
- Teammates' bucket access: not recorded.
- D9 is decided in ADR-0001; the selected audit inputs are proposed in PR #4 and available to teammates after it merges.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M2-03.1 | `docs/setup.md`: prerequisites (Docker, uv, make, gcloud), `gcloud auth login` and `gcloud auth application-default login`, cloning, `make run`, troubleshooting (403 / reauth: stop and ask the owner, AGENTS.md section 3), Apple Silicon `--platform linux/amd64` note | doc | none | todo |
| M2-03.2 | Access table: per teammate handle (no email addresses in the repo): bucket read granted y/n, Docker installed y/n, W&B / Vertex / API-key access to be filled in later plans | table in this file's Audit log or `docs/setup.md` | the **owner** grants bucket IAM per account (a permission change) | todo |
| M2-03.3 | Choose and create the Docker host(s): (A) Docker Desktop on at least two teammates' machines; (B) one small GCE VM (suggest 4 vCPU / 16 GB / 100 GB disk, Ubuntu, Docker, uv, make) created by a committed script `deploy/gce/create_vm.sh` with labels `project=claimledger`, auto-stop; **[SIDE EFFECT]** B costs money and needs D10 approval | A always; B if approved | A none; B cloud spend | todo |
| M2-03.4 | Screenshot of running instances: `docker ps` / `docker compose ps` on A and the VM list in the GCP console for B | `docs/evidence/ms2/instances.png` | none | todo |
| M2-03.5 | File the GPU quota request for MS3 training (Vertex AI custom training: one GPU type, one region, the count M3-02 needs, e.g. 1 x A100 or 1-2 x L4; confirm what the project allows). Record request id and date here | quota request (no cost by itself) | none; needs the billing owner | todo |
| M2-03.6 | Cost guardrails: a budget alert, labels on every resource, VM auto-stop, a one-line "what is running and who owns it" table | budget alert; table | **[SIDE EFFECT]** creating a budget alert; amounts set by the budget owner | todo |
| M2-03.7 | Cold-start test: someone who has not touched the repo follows `docs/setup.md` on a fresh machine or the VM and reaches `make run`; record elapsed time and every stumble; fix the doc | report in this file's Audit log | none | todo |

## Acceptance
- `docs/setup.md` followed by a second person without help reaches `make run` (M2-03.7) and the failures are folded back into the doc.
- Screenshot exists and shows real running containers or instances, with the date visible.
- GPU quota request filed, with id and date recorded; the answer, when it arrives, is written here.

## Assumptions to verify
| # | Assumption | How to check |
|---|---|---|
| 1 | The project has a billing-enabled GCP project we may use for a VM | `gcloud config get-value project`; ask the bucket owner |
| 2 | The bucket owner can grant read access per account | `gcloud storage buckets get-iam-policy gs://claimledger` (owner only) |
| 3 | A100/L4 quota is not already available | GCP console > IAM > Quotas, filter "custom model training" |
| 4 | Students can still get GPU quota quickly | unknown: that is why this task is first; ask the TF what other teams do |

## Decisions for the auditor
| Decision | Options | Default | Consequence |
|---|---|---|---|
| Docker host (D10) | local only; local + one GCE VM | local + one small VM, turned off after the screenshot and the cold-start test | the VM is also the clean machine that `make run` needs to be proven on |
| Region | us-central1 vs another | the bucket's region, to avoid egress | check `gcloud storage buckets describe gs://claimledger --format='value(location)'` |
| Who is billing owner | named person | TBD | all D10 approvals go through them |

## Risks and fallbacks
- GPU quota can take days or be refused. Fallbacks for M3-02: a smaller GPU, a rented GPU outside GCP (an ask-first item, then M3-03's Vertex requirement needs a documented equivalent per the course page), or a smaller model.
- A VM left running costs money: auto-stop and the cost table are part of the task, not an option.
- Credentials: never copy `~/.config/gcloud` into an image or the repo; mount it read-only at run time.

## Audit log
| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-08 | juyuan (owner) | modify | D9 decision recorded in ADR-0001; selected process audit inputs are proposed in PR #4. |
| | | | |

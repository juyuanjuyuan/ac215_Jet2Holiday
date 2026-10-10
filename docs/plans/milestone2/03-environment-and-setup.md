---
title: A local container environment, setup documentation and a screenshot of running containers
plan_id: M2-03
milestone: 2
stage: infra
status: done
owner: juyuan
reviewers: []
internal_due: 2026-10-12
depends_on: []
course_reqs: [C2.1]
proposal_refs: []
created: 2026-10-08
updated: 2026-10-10
---

# M2-03 Environment and setup

> Part of Milestone 2 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal

Anyone on the team can set up the repo from `docs/setup.md`; Docker Desktop runs containers on the owner's Mac and on at least one teammate's machine (no cloud VM, D10); a screenshot of the running containers exists.

## Requirement trace

- C2.1: virtual machines/environments to support containers; clear setup documentation; screenshot of running instances (cloud or local).
- Project: `AGENTS.md` section 3 (credentials stay on your machine; bucket access is granted per Google account).

## Current state (as of 2026-10-09)

- Owner's machine (Apple Silicon, macOS 26.6.2): `uv` 0.12.5, `gcloud` 586.0.0 and GNU Make 3.81 installed; `gh` is not. **Docker Desktop 4.90.0 runs**: `docker version` prints a `Server:` section (Engine 29.7.2, `linux/arm64`), Compose v5.5.1, Rosetta works (`arch -x86_64 /usr/bin/true` exits 0), no containers and no images yet (verified 2026-10-09, output in `docs/worklog/juyuan/1009.md`). On 2026-10-08 the engine did not start (`Failed to install Rosetta`, `Bad CPU type`); the steps taken in between are not recorded, so the Rosetta procedure in `docs/setup.md` section 9 is the documented fix, not a measured one.
- All team machines are Apple-Silicon Macs (owner, 2026-10-09). A teammate's Mac (Brian Fan, GitHub `longtimenos`) is the second Docker host: verified 2026-10-09 (Docker Desktop 4.91.0, Engine 29.8.0, `linux/arm64`; `docs/worklog/longtimenos/1009.md`).
- Bucket read access is granted per Google account by the bucket owner (AGENTS.md section 3) and was granted to the teammates (2026-10-08, reconfirmed 2026-10-09; the repo does not record accounts, only this fact). `longtimenos` confirmed it on 2026-10-09 with `gcloud storage ls gs://claimledger/raw/` (with a Harvard Google account; a personal account got `403`).
- A GCP server is planned for after MS2 (owner, 2026-10-09). It is not part of this plan (D10: no cloud spend in MS2).
- Update 2026-10-10: the sample stack of M2-01 (`make run`) runs on the owner's Mac (api and frontend healthy, resolve exited 0) and the six project images are built; build state and gaps: [`docs/pipeline.md`](../../pipeline.md). `docs/setup.md` exists (M2-03.1).
- D9 is decided in ADR-0001; the selected audit inputs are on `main` since PR #4.
- Update 2026-10-10 13:20 EDT: M2-03.4 is done (`docs/evidence/ms2/instances.png`). The optional M2-03.5 was cut the same day (owner, chat), so every task is `done` or `cut` and the plan is `done` (AGENTS.md section 9, rule 3).

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M2-03.1 | `docs/setup.md`: prerequisites (Docker Desktop, uv, make, gcloud), `gcloud auth login` and `gcloud auth application-default login`, cloning, `make run`, troubleshooting: 403 / reauth (stop and ask the owner, AGENTS.md section 3); Apple Silicon: Docker Desktop needs Rosetta 2 (`softwareupdate --install-rosetta`), and `--platform linux/amd64` for images that must also build on amd64 | doc | none | done 2026-10-09: [`docs/setup.md`](../../setup.md); the `make run` section says "not available yet" until M2-01.5 (update it then) |
| M2-03.2 | Access: bucket read access was granted to the teammates by the owner on 2026-10-08 (done, outside git). `docs/setup.md` gets a short section listing, by handle (no email addresses in the repo), who has bucket read access and who has Docker running | section in `docs/setup.md` | none | done 2026-10-10: section 6 has the owner's row and `longtimenos` (bucket listing and Docker verified 2026-10-09). The owner decided that these two verified machines are enough for now; every other teammate adds a row (handle and date) in the PR where they first set up their machine |
| M2-03.3 | Docker host: Docker Desktop running on the owner's Mac and on at least one teammate's machine. No VM (D10) | engine up on both: `docker version` shows a Server section | none | done 2026-10-09: owner's Mac and the second machine (Brian Fan, GitHub `longtimenos`, Docker Desktop 4.91.0, engine `linux/arm64`), see [`docs/worklog/longtimenos/1009.md`](../../worklog/longtimenos/1009.md) |
| M2-03.4 | Screenshot of running containers: `docker ps` / `docker compose ps` with the date visible | `docs/evidence/ms2/instances.png` | none | done 2026-10-10: [`docs/evidence/ms2/instances.png`](../../evidence/ms2/instances.png), the owner's terminal capture: `date` (Sat Oct 10 11:18:20 EDT 2026), `git rev-parse --short HEAD` (`545a1ac`), `docker compose ps -a` (api and frontend `Up 10 hours (healthy)`, resolve `Exited (0)`) and `curl localhost:9000/health` (`{"status":"ok",...}`). It was first saved in `docs/plans/milestone2/` and moved to the evidence directory |
| M2-03.5 | Optional: someone who has not touched the repo follows `docs/setup.md` on their own machine and reaches `make run`; record elapsed time and every stumble; fix the doc | report in this file's Audit log | none | cut 2026-10-10 by the owner (chat): it duplicates the cold run of [M2-08.5](08-delivery-and-presentation.md), which now carries its content (follow `docs/setup.md` from a clone on someone else's machine, record the elapsed time and every stumble, fold the stumbles back into the doc). Nothing was run for it |

## Acceptance

- `docker version` on the owner's Mac prints a Server section (the engine runs); the output is pasted into the work log entry.
- Screenshot exists and shows real running containers, with the date visible.
- M2-03.5 is `cut` (2026-10-10): the check that a second person reaches `make run` from `docs/setup.md` is done by M2-08.5, not here.

## Assumptions to verify

| # | Assumption | How to check |
|---|---|---|
| 1 | The bucket owner can grant read access per account | done by the owner on 2026-10-08; to check, a teammate runs `gcloud storage ls gs://claimledger/raw/` and sees objects (owner's own listing works, 2026-10-09; `longtimenos` confirmed it on 2026-10-09; the other teammates confirm when they first set up and add their row) |
| 2 | Installing Rosetta fixes Docker Desktop's engine start on the owner's Mac | 2026-10-09: Rosetta is present and `docker version` shows a Server section; that the Rosetta install was the cause is not recorded |

## Decisions for the auditor

| Decision | Options | Default | Consequence |
|---|---|---|---|
| Docker host (D10, MS2 part) | local only; local + one GCE VM | local only (ADR-0002); the owner plans a GCP server after MS2 (2026-10-09), which needs its own D10 approval and plan | the course asks for "virtual machines or environments" and a screenshot "cloud or local"; no cloud spend in MS2. A GCP VM is probably `linux/amd64` while every team Mac is `arm64`: M2-01 builds and runs once with `--platform linux/amd64` |

## Risks and fallbacks

- Docker Desktop still does not start after Rosetta: read `~/Library/Containers/com.docker.docker/Data/log/host/com.docker.backend.log`; fallback for the screenshot and the builds is a teammate's machine (that is why .3 asks for two hosts).
- Credentials: never copy `~/.config/gcloud` into an image or the repo; mount it read-only at run time.

## Audit log

| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-08 | juyuan (owner) | modify | D9 decision recorded in ADR-0001; selected process audit inputs are proposed in PR #4. |
| 2026-10-09 | juyuan (owner) | follow | Owner of M2-01, M2-02 and M2-03 is juyuan; all teammates use Apple-Silicon Macs; a teammate's Mac (Brian Fan, GitHub `longtimenos`) is the second Docker host; the GCP server comes after MS2. Current state refreshed (the engine runs now), M2-03.1 done, status `in-progress`. |
| 2026-10-09 | longtimenos | follow | Ran the M2-03.3 check on the second host: Docker engine up, bucket listing and ADC work, process tests 77 passed / 13 skipped (no local processed run). M2-03.3 done; M2-03.2 still waits for the other teammates. |
| 2026-10-10 | juyuan (owner) | modify | M2-03.2 is closed with two rows: the owner's and `longtimenos`'. The task no longer waits for the other teammates; each of them adds a row in the PR where they first set up their machine (`docs/setup.md` section 6). |
| 2026-10-10 | juyuan (owner) | follow | Screenshot of the running sample stack filed as `docs/evidence/ms2/instances.png`; M2-03.4 `done`. The plan stays `in-progress` until the optional M2-03.5 is done or cut; no index or roadmap row changes. |
| 2026-10-10 | juyuan (owner) | modify | M2-03.5 (optional third-person run of `docs/setup.md`) is `cut`: it duplicates M2-08.5, which now says it also covers it. All tasks are `done` or `cut`, so the plan is `done`; the milestone index and the roadmap row copy that status. |
| | | | |

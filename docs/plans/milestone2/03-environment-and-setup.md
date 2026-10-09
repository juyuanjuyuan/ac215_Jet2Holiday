---
title: A local container environment, setup documentation and a screenshot of running containers
plan_id: M2-03
milestone: 2
stage: infra
status: proposed
owner: TBD
reviewers: []
internal_due: 2026-10-12
depends_on: []
course_reqs: [C2.1]
proposal_refs: []
created: 2026-10-08
updated: 2026-10-08
---

# M2-03 Environment and setup

> Part of Milestone 2 ([index](README.md), [roadmap](../README.md)). Editing this file? Mirror status/owner/date/dependency changes in the index and the roadmap in the same PR (AGENTS.md section 9).

## Goal
Anyone on the team can set up the repo from `docs/setup.md`; Docker Desktop runs containers on the owner's Mac and on at least one teammate's machine (no cloud VM, D10); a screenshot of the running containers exists.

## Requirement trace
- C2.1: virtual machines/environments to support containers; clear setup documentation; screenshot of running instances (cloud or local).
- Project: `AGENTS.md` section 3 (credentials stay on your machine; bucket access is granted per Google account).

## Current state (as of 2026-10-08)
- Owner's machine (Apple Silicon, macOS 26.6.2, 48 GB RAM): `uv` and `gcloud` installed; `gh` is not. Docker Desktop 4.90.0 was installed on 2026-10-08 but **its engine does not start**: the log says `installing Rosetta: ... Failed to install Rosetta` and `arch -x86_64` fails with `Bad CPU type`, so Rosetta 2 is missing. The fix needs an administrator: `sudo softwareupdate --install-rosetta --agree-to-license`, then quit the leftover `com.docker.backend` processes and reopen Docker Desktop. Not yet done as of this entry; it belongs in the troubleshooting section of `docs/setup.md`.
- Bucket read access is granted per Google account by the bucket owner (AGENTS.md section 3). The owner granted it to the teammates on 2026-10-08 (the repo does not record accounts, only this fact).
- Nothing has been built in a container.
- D9 is decided in ADR-0001; the selected audit inputs are on `main` since PR #4.

## Tasks

| Id | Task | Output | Side effect | Status |
|---|---|---|---|---|
| M2-03.1 | `docs/setup.md`: prerequisites (Docker Desktop, uv, make, gcloud), `gcloud auth login` and `gcloud auth application-default login`, cloning, `make run`, troubleshooting: 403 / reauth (stop and ask the owner, AGENTS.md section 3); Apple Silicon: Docker Desktop needs Rosetta 2 (`softwareupdate --install-rosetta`), and `--platform linux/amd64` for images that must also build on amd64 | doc | none | todo |
| M2-03.2 | Access: bucket read access was granted to the teammates by the owner on 2026-10-08 (done, outside git). `docs/setup.md` gets a short section listing, by handle (no email addresses in the repo), who has bucket read access and who has Docker running | section in `docs/setup.md` | none | todo |
| M2-03.3 | Docker host: Docker Desktop running on the owner's Mac and on at least one teammate's machine. No VM (D10) | engine up on both: `docker version` shows a Server section | none | todo |
| M2-03.4 | Screenshot of running containers: `docker ps` / `docker compose ps` with the date visible | `docs/evidence/ms2/instances.png` | none | todo |
| M2-03.7 | Optional: someone who has not touched the repo follows `docs/setup.md` on their own machine and reaches `make run`; record elapsed time and every stumble; fix the doc | report in this file's Audit log | none | todo (optional) |

## Acceptance
- `docker version` on the owner's Mac prints a Server section (the engine runs); the output is pasted into the work log entry.
- Screenshot exists and shows real running containers, with the date visible.
- If M2-03.7 is done: the second person reached `make run` without help and the stumbles are folded back into the doc.

## Assumptions to verify
| # | Assumption | How to check |
|---|---|---|
| 1 | The bucket owner can grant read access per account | done by the owner on 2026-10-08; to check, a teammate runs `gcloud storage ls gs://claimledger/raw/` and sees objects |
| 2 | Installing Rosetta fixes Docker Desktop's engine start on the owner's Mac | after the install: `docker version` shows a Server section (not verified yet) |

## Decisions for the auditor
| Decision | Options | Default | Consequence |
|---|---|---|---|
| Docker host (D10, MS2 part) | local only; local + one GCE VM | local only (ADR-0002) | the course asks for "virtual machines or environments" and a screenshot "cloud or local"; no cloud spend in MS2 |

## Risks and fallbacks
- Docker Desktop still does not start after Rosetta: read `~/Library/Containers/com.docker.docker/Data/log/host/com.docker.backend.log`; fallback for the screenshot and the builds is a teammate's machine (that is why .3 asks for two hosts).
- Credentials: never copy `~/.config/gcloud` into an image or the repo; mount it read-only at run time.

## Audit log
| Date | Auditor | Verdict (follow / modify / reject) | What changed |
|---|---|---|---|
| 2026-10-08 | juyuan (owner) | modify | D9 decision recorded in ADR-0001; selected process audit inputs are proposed in PR #4. |
| | | | |

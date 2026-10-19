# Setup: a local container environment on a Mac

How to get this repository running on your own machine, what to check, and what to do when it fails.
Course item: C2.1 (environment that supports containers, setup documentation, screenshot of running instances). Plan: `docs/plans/milestone2/03-environment-and-setup.md`.

**Scope (ADR-0002, D10):** for Milestone 2 the container host is **Docker Desktop on your own Mac**. There is no cloud VM and no cloud spend in MS2.
A GCP server is planned for later; it needs its own approval and plan, and nothing below depends on it (see section 8 for the one thing to keep in mind).

**What works today (as of 2026-10-09):** the Docker engine, the Python stages without Docker, and bucket access are verified on the owner's Mac (section 7).
**Run on the owner's Mac on 2026-10-10 (M2-01):** `make run` (sample profile) and the six project images; `make run-full` ran once (ingest `--dry-run`, `process --stage all`; `docs/evidence/ms2/run_full_check.md`). **Cold run (M2-08.5, 2026-10-18):** a fresh clone with the base images, the project images and the build cache removed, on a second Mac (arm64; not a clean machine, `uv`, `gcloud` and Docker were already set up): `make run` exit 0 in 38 s, `extract`, `resolve` and `predict` `Exited (0)`, `api` and `frontend` healthy, the page shows a verdict and the baselines of a claim (`docs/evidence/ms2/cold_run_20261018/`). **Not run:** a machine with only Docker and make, and `linux/amd64`. Section 5 says what is verified.

## 1. What you need

Versions are those verified on the owner's Mac on 2026-10-09 (macOS 26.6.2, Apple Silicon, `arm64`). Newer is normally fine; if something breaks on a different version, say so in your work log entry.

| Tool | Verified version | Needed for | Install |
|---|---|---|---|
| Docker Desktop | 4.90.0 (Engine 29.7.2, Compose v5.5.1, buildx v0.36.1) | building and running the containers | https://docs.docker.com/desktop/setup/install/mac-install/ |
| Rosetta 2 | present (`oahd` running) | Docker Desktop's engine on Apple Silicon, and `linux/amd64` images (section 8) | `sudo softwareupdate --install-rosetta --agree-to-license` (administrator) |
| `uv` | 0.12.5 (the stage Dockerfiles pin the same version) | Python environments per stage (`uv sync --frozen`, `uv run --project src/<stage> ...`) | https://docs.astral.sh/uv/getting-started/installation/ |
| `gcloud` | Google Cloud SDK 586.0.0 | access to `gs://claimledger` | https://cloud.google.com/sdk/docs/install |
| `make` | GNU Make 3.81 (the one macOS ships with the Command Line Tools) | `make run` (from M2-01) | `xcode-select --install` |
| `git` | 2.50.1 (Apple Git) | clone, branches | with the Command Line Tools |

You do not install Python yourself: `uv` creates each stage's environment from its `pyproject.toml` and `uv.lock` (not verified on a machine that has no Python).
`gh` (the GitHub CLI) is not installed on the owner's Mac and is not required; open pull requests on github.com.

Docker Desktop's virtual machine gets 8 GB of memory by default (7.75 GiB measured on the owner's Mac). Whether that is enough for the `process` stage in a container is **not measured yet**;
if a container dies with exit code 137 raise it in Docker Desktop > Settings > Resources.

## 2. Google Cloud access (bucket `gs://claimledger`)

Access is granted **per Google account** by the bucket owner (AGENTS.md section 3). The owner granted read access to the teammates (section 6). Nobody gets a key file; you log in with your own account:

```bash
gcloud auth login                         # the CLI (gcloud storage ls ...)
gcloud auth application-default login     # "ADC": what Python code and containers use
gcloud auth list                           # the account marked * must be the one that was granted access
gcloud storage ls gs://claimledger/        # expect: annotations/ pilot/ processed/ raw/ runs/
```

The two logins are separate and expire separately: on the owner's Mac the CLI has said `Reauthentication failed` while ADC still worked, so a Python script can run when `gcloud storage ls` cannot. If you have several Google accounts, check which one is marked `*`; the wrong one gives `403`.

**If you get `403` or `Reauthentication failed` after logging in with the right account: stop and ask the bucket owner.** Do not look for a workaround, do not ask anyone for a key file (AGENTS.md section 3).
Never copy `~/.config/gcloud`, a key, a token or an `.env` into the repository or into an image; containers get ADC by mounting it read-only at run time.

Reading is enough for everything in MS2. Writes to `gs://claimledger` (publishing a layer) are the owner's decision and are never part of setup or of `make run`.

## 3. Clone and check the Python side

```bash
git clone https://github.com/juyuanjuyuan/ac215_Jet2Holiday.git
cd ac215_Jet2Holiday
uv run --project src/process pytest tests/process -q -rs
```

Expected on the owner's Mac (2026-10-09, `main` at `58a302c`): `89 passed, 1 xfailed`, no skipped test. The data-level checks in `tests/process/test_run_outputs.py` **skip** on a machine that has no local processed run
(`ingest_outputs/processed_local/`, gitignored, owner's machine only): a clean clone will show skipped tests, and "skipped" is not "passed" (AGENTS.md section 4); report the skipped count.

## 4. Check that Docker works on your machine

```bash
docker version            # must print a "Server:" section. Only "Client:" means the engine is not running
docker compose version    # must print a version (compose v2 or newer)
docker ps                 # an empty table is fine
```

This proves the engine is up. It does **not** prove that a project image builds or runs (see section 5 for what was built and run).

## 5. Run the pipeline (sample profile run on the owner's Mac)

As of 2026-10-10 `make run` built and ran the sample stack on the owner's Mac (`resolve` exited 0, `api` and `frontend` healthy). That Mac has `uv` and `gcloud` installed, so this is **not** a clean-clone run. On 2026-10-18 `make run` also ran from a fresh clone on a second Mac after the images and the build cache were removed (M2-08.5; that Mac had `uv` and `gcloud` too): exit 0 in 38 s, `extract`, `resolve` and `predict` `Exited (0)`, `api` and `frontend` healthy. Nobody has yet run it on a machine with only Docker and make, or on `linux/amd64`. The build state of every image is in `docs/pipeline.md` ("Build state", "Known gaps").

```bash
make run          # needs only Docker and make: builds the images, starts extract -> resolve -> predict -> api -> frontend, waits until healthy
curl -s localhost:9000/health
open http://localhost:3000/
make down         # make clean also deletes out/ and .data_versions.env
```

`make run` reads the committed `data/sample/processed/` (the first five companies of `proc_20261002_r2`, built with `scripts/make_sample.py`); if that directory is missing the `resolve` container exits and the stack stops there.
`make run-full` (owner's Mac only) needs `SEC_USER_AGENT`, the gcloud ADC mounted read-only and the 7.8 GB raw cache; it never writes to the bucket. Stages and ports: `docs/pipeline.md`.
You can still run a stage without Docker from the repository root, for example `uv run --project src/process python -m src.process.run ...` (see `src/process/README.md`).

## 6. Who has access and whose Docker is verified

By GitHub handle; no e-mail addresses in the repository. "Granted" is the owner's statement (the bucket's permissions are not stored in git). "Verified" means the person ran the section 2 and 4 commands and the output is in a work log entry.

| Handle | Bucket read | Docker engine on their machine |
|---|---|---|
| `juyuan` (owner) | owner | verified 2026-10-09: Docker Desktop 4.90.0, `Server:` section, engine `linux/arm64`; see `docs/worklog/juyuan/1009.md` |
| `longtimenos` | verified 2026-10-09: `gcloud storage ls gs://claimledger/raw/` lists `edgar-index/ edgar-xbrl/ edgar/`, ADC reads an object | verified 2026-10-09: Docker Desktop 4.91.0, `Server:` section, engine `linux/arm64` (second host, M2-03.3); see `docs/worklog/longtimenos/1009.md` |
| other teammates | granted by the owner (same statement) | no row yet. Two verified machines (the owner's and `longtimenos`') are enough for now; each person adds a row (their handle and the date) in the PR where they first set up their machine, after running sections 2 and 4 |

**What a second host still has to run (plan M2-01.6).** The `longtimenos` row above means Docker starts there; nothing of this repository has been built or run on that machine yet (`docs/worklog/longtimenos/1009.md`: "no `docker run`, `docker build` or `docker pull`"). About 10 minutes, no credentials, no network at run time after the base images are pulled:

```bash
git checkout main && git pull
make run                               # builds the images, starts extract -> resolve -> predict -> api -> frontend, waits until healthy
docker compose ps -a                   # api and frontend must say healthy; extract, resolve and predict Exited (0)
curl -s localhost:9000/health          # {"status":"ok",...}
docker image ls 'claimledger-*'        # tags and sizes
git rev-parse HEAD; uname -m; date     # commit, architecture, date
make down
```

Paste the output (and the Docker Desktop version) into an entry of your own work log, with the commit hash. If something fails, paste the failure too: it goes into `docs/pipeline.md` "Troubleshooting". The owner then copies the result into `docs/pipeline.md` "Build state". `make run-full` is not needed on the second host.

## 7. What was run on the owner's Mac (2026-10-09)

Read-only checks, nothing pulled or built: `docker version` (Server: Docker Desktop 4.90.0, Engine 29.7.2, `linux/arm64`), `docker compose version` (v5.5.1), `docker ps` (no containers, no images),
`arch -x86_64 /usr/bin/true` (exit 0, so Rosetta works), `gcloud storage ls gs://claimledger/` (the five prefixes above) and the test command in section 3. The log lines are in `docs/worklog/juyuan/1009.md`.
Not run: any `docker run` or `docker build` (that needs a base-image download and belongs to M2-01.6).

## 8. Apple Silicon now, probably amd64 later

Every Mac used by the team is Apple Silicon, so images built locally are `linux/arm64`. Most Google Compute Engine machine types are x86-64 (`linux/amd64`; Arm types exist but are not the default).
An `arm64` image will not start on an `amd64` host. Before anything is deployed, build with `docker buildx build --platform linux/amd64 ...` (slower under emulation) and run it once.
Checked once on 2026-10-10 (assumption 4 of the M2-01 plan): the `ingest`, `process`, `resolve`, `api` and `frontend` Dockerfiles built for `linux/amd64` on the owner's Mac, and `ingest`, `process` (`--help`) and `api` (`/health`) ran under emulation. **Still untested:** an amd64 image on a real amd64 host, and the whole stack as amd64. Details: `docs/pipeline.md` "Build state".

## 9. Troubleshooting

**`docker version` shows only `Client:` / "Cannot connect to the Docker daemon".**
Look at `~/Library/Containers/com.docker.docker/Data/log/host/com.docker.backend.log`. If it says `installing Rosetta ... Failed to install Rosetta`, and `arch -x86_64 /usr/bin/true` prints `Bad CPU type in executable`, Rosetta 2 is missing:

```bash
sudo softwareupdate --install-rosetta --agree-to-license     # needs an administrator account
```

Then quit Docker Desktop (menu bar > Quit), make sure no `com.docker.backend` process is left (`pgrep -fl com.docker.backend`; `pkill -f com.docker.backend` if one is), and open Docker Desktop again.
This was the failure on the owner's Mac on 2026-10-08. On 2026-10-09 the engine runs and Rosetta is present; the exact steps the owner took in between are not recorded, so this procedure is the documented fix, not a measured one.

**`403` / `Reauthentication failed` from gcloud or Python.** Section 2: check the `*` account, log in again, and if it persists stop and ask the bucket owner.

**`make run` stops at `resolve` (exit 2: no parquet tables).** `data/sample/processed/` is missing from your checkout (it is committed since 2026-10-10): pull the branch; only the owner can rebuild it, with `scripts/make_sample.py` and the local r2.

**A container is killed with exit code 137.** Out of memory in Docker Desktop's VM (section 1).

**Another problem.** Add what you saw and what fixed it to this section in your PR, so the next person does not repeat it.

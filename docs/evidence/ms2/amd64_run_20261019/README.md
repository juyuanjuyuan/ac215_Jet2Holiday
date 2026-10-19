# M2-01.6 amd64 run, 2026-10-19 (ewu18)

Output of the commands, in the order they were run. Fresh clone of `main` at `9ce1a019658b3256f232c01b749ce246e7059d59`, real `linux/amd64` host: WSL2 (x86_64, 16 CPUs, 31 GiB for Docker), Docker engine 29.6.2, Compose v5.3.1, GNU Make 4.3. Written up in `docs/worklog/ewu18/1019.md` (entry "M2-01.6"). Not a clean machine: the build cache was not cleared beforehand (some shared layers show `CACHED`; every `uv sync` layer ran). `make run-full` was not run (needs GCS credentials, `SEC_USER_AGENT` and the raw cache); no credentials were mounted, nothing was written to GCS. Started 01:51:45 EDT, `make down` done 01:55:06 EDT.

| File | Step |
|---|---|
| `00-machine-and-start.txt` | `uname -m`, start time, Docker server version and arch, CPUs and memory, compose and make versions |
| `01-clone.txt` | no stack running in the existing checkout (so no `make down` there), `git clone`, commit hash |
| `02-make-run.txt` | ports 3000/9000 free, then `time make run` with the full build log (exit 0, 1 min 18 s) |
| `03-checks.txt` | `docker compose ps -a` (extract, resolve, predict `Exited (0)`; api, frontend healthy), `/health`, `/version` (`code_commit` = the cloned commit, stages extract and resolve), page HTTP 200 |
| `04-claim-api.txt` | claim `6da5f7e5122fd22a1cba#1` through the frontend's `/api` proxy: FB FY2022Q1, verdict `fulfilled`, actual 27908000000, 4 baselines |
| `05-arch-and-logs.txt` | `uname -m` inside the api container (`x86_64`), `make logs` (first line of each container is `DATA_VERSION`; extract: "2000 ext_doc_v1 records ... schema v0 valid") |
| `06-build-full-tools.txt` | `time docker compose --profile full --profile tools build` (build only, exit 0, 40 s) |
| `07-full-images-help.txt` | ingest (`ingest_edgar.py` and `ingest_market.py`) and process started with `--help`, no credentials mounted; `platform.machine()`, pandas and pyarrow versions inside the process image (`x86_64 3.0.6 25.0.1`) |
| `08-images.txt` | architecture and size of the eight images (all `amd64`), `docker image ls`; note on the api image tag (below) |
| `09-make-down.txt` | `make down`, compose empty, ports closed, end time |

Caveat (`08-images.txt`): step 06 calls `docker compose build` directly, not through `make`, so `GIT_COMMIT` is not exported and compose rebuilds the api image with `GIT_COMMIT=unknown` under the same `claimledger-api:dev` tag. The running api container kept the image `make run` built, so `/version` in `03-checks.txt` shows the right commit. Build the images through `make` (or export `GIT_COMMIT`) when the commit matters.

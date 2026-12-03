# MS4 cold run: deployment-readiness test (M4-09.2, course item C4.6)

Captured by an agent session for juyuanjuyuan on 2026-12-03, 09:21-09:22 EST (work log `docs/worklog/juyuanjuyuan/1203.md`).

- **Commit:** `main` at `d0c5b4d8f0694d76ab90df631b26f60cdcd2be0a` (2026-12-03 00:06 EST, merge of PR #249), a fresh `git clone` from
  GitHub into a new empty directory; `git status --short` empty.
- **Machine:** the owner's Mac, macOS 26.6.2 arm64, Docker Engine 29.7.2, Docker Compose v5.5.1. The base images (`python:3.13-slim`,
  `node:22-alpine`) were already on this machine, so they were not pulled; every stage image was rebuilt with `--no-cache`.
- **Not covered:** a machine other than the owner's, and someone who did not write the recipe (ewu18's M4-09.2 attempt in a cloud
  container, 2026-11-30, stopped because the container could not pull base images: `docs/worklog/ewu18/1130.md` on branch
  `ewu18/docs-m4-09-cold-run`). The MS2 runs on teammates' Macs and a `linux/amd64` host are in `docs/evidence/ms2/run.log`.

## Result

| Check (M4-09.2) | Result |
|---|---|
| (1) one command starts every service of the default profile | **pass**: `make run` built and started extract (replay) -> resolve -> predict -> api -> frontend; api and frontend `healthy`; the three batch containers exited 0 |
| (2) the frontend at `http://localhost:3000` shows data from the API at `http://localhost:9000` | **pass**: the page, its `/api/` proxy to the API, five companies, an open claim and its prediction through the proxy; `tests/system` 10 passed (HTTP and headless Chromium) |
| (3) no file edited, no environment variable set | **pass**: `make run` under `env -i` with only `HOME` and `PATH`; `docker compose config` warns about no unset variable (the `required: true` lines below are the `depends_on` entries, and `required: false` is the optional `.data_versions.env`) |

What the sample stack shows: the five committed sample companies (AAPL, GOOG, MSFT, AMZN, FB) and the M2-09 baselines; the
calibration and ladder tables are `unavailable` with their reason (no serving bundle), and the live claim shows the development base
rate. The full data are on the deployed API (`README.md`, "The application").

## Transcript

Commands in the order they ran (`$`), with their output; Docker's per-layer build lines are left out. `[exit, seconds]` after each.

```
$ git clone --quiet --branch main https://github.com/juyuanjuyuan/ac215_Jet2Holiday.git repo
[exit 0, 4 s]

$ git log -1 --format='%H %cd %s'
d0c5b4d8f0694d76ab90df631b26f60cdcd2be0a Thu Dec 3 00:06:31 2026 -0500 Merge pull request #249 from juyuanjuyuan/emilyyyliuu/selection-m4-03
[exit 0, 0 s]

$ git status --short
[exit 0, 0 s]

$ docker compose config 2>&1 | grep -iE 'required|not set|warn' || echo 'none'
        required: true
        required: true
        required: true
        required: true
        required: true
      required: false
[exit 0, 0 s]

$ docker compose build --no-cache --quiet
 Image claimledger-predict:dev Built
 Image claimledger-resolve:dev Built
 Image claimledger-api:dev Built
 Image claimledger-extract:dev Built
 Image claimledger-frontend:dev Built
[exit 0, 35 s]

$ env -i HOME="$HOME" PATH="$PATH" make run
docker compose build versions
docker compose run --rm versions
mkdir -p out
docker compose up --build --detach --wait
 Container claimledger-extract-1 Exited
 Container claimledger-resolve-1 Exited
 Container claimledger-predict-1 Exited
 Container claimledger-api-1 Healthy
 Container claimledger-frontend-1 Healthy
docker compose ps
NAME                     IMAGE                      COMMAND                  SERVICE    CREATED          STATUS                    PORTS
claimledger-api-1        claimledger-api:dev        "deploy/entrypoint.s…"   api        22 seconds ago   Up 11 seconds (healthy)   0.0.0.0:9000->9000/tcp, [::]:9000->9000/tcp
claimledger-frontend-1   claimledger-frontend:dev   "/docker-entrypoint.…"   frontend   22 seconds ago   Up 5 seconds (healthy)    0.0.0.0:3000->3000/tcp, [::]:3000->3000/tcp
api:      http://localhost:9000/health
frontend: http://localhost:3000/
[exit 0, 26 s]

$ curl -s -w '\nHTTP %{http_code}\n' http://localhost:9000/health
{"status":"ok","data_version":"DATA_VERSION container=api profile=sample reads=verdicts:resolve_v0@8a6317e9b399 writes=- file_updated=2026-11-24","model_version":"baseline"}
HTTP 200
[exit 0, 0 s]

$ curl -s -o /dev/null -w 'HTTP %{http_code} %{content_type}\n' http://localhost:3000/
HTTP 200 text/html
[exit 0, 0 s]

$ curl -s -w '\nHTTP %{http_code}\n' http://localhost:3000/api/v1/health
{"status":"ok","data_version":"DATA_VERSION container=api profile=sample reads=verdicts:resolve_v0@8a6317e9b399 writes=- file_updated=2026-11-24","model_version":"baseline"}
HTTP 200
[exit 0, 0 s]

$ curl -s http://localhost:3000/api/v1/companies | python3 -c '... print(d["n"], tickers)'
5 ['AAPL', 'GOOG', 'MSFT', 'AMZN', 'FB']
[exit 0, 0 s]

$ curl -s 'http://localhost:3000/api/v1/claims?state=open&limit=1' | python3 -c '... print(d["n"], first claim_id)'
1 5ec5dd2ac2e27a0309f1#2
[exit 0, 0 s]

$ curl -s -X POST http://localhost:3000/api/v1/predict -H 'Content-Type: application/json' -d '{"claim_id": "5ec5dd2ac2e27a0309f1#2"}' | python3 -c '... print(p_fulfilled)'
p_fulfilled 0.9881
[exit 0, 0 s]

$ SYSTEM_STACK=1 uv run --no-project --with pytest --with playwright==1.65.2 python -m pytest tests/system -q -rs
..........                                                               [100%]
10 passed in 8.08s
[exit 0, 8 s]

$ make down
docker compose down --remove-orphans
[exit 0, 1 s]
```

The same morning, before this run, `make run` on a checkout of the same commit with cached images came up in 38 s, and the five
screens were opened in a browser at `http://localhost:3000` (companies, live claim with a prediction and its template explanation,
calibration and ladder with their `unavailable` reason).

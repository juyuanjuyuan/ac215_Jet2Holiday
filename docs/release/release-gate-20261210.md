# Release gate, 2026-12-10 (M5-08.3)

Gate of `skills/4-service-and-deploy.md` 4.4, run by longtimenos (agent session) on a fresh `git clone` of `main` at `71d94c78`
(merge of #299, 2026-12-10). Machine: the owner's Mac, Docker 29.8.0. Outputs: [`gate_20261210/`](gate_20261210/).

**Verdict: not released.** Two items fail (C: a joint restart of the local stack; D: the README's known gaps are out of date), see the
last section. Everything else passed. The gate runs again on the final commit on 12-13 (plan M5-08, risks).

## A. Source

| Check | How | Result |
|---|---|---|
| API contract | `info.version` of `docs/api/openapi.yaml`, `CONTRACT_VERSION` in `src/api/main.py`, `/v1/version` of both services | 1.5.0 everywhere |
| Keys and tokens | the 8 patterns of [secrets-scan-20261209.md](secrets-scan-20261209.md), whole history and tree (`gate_20261210/scan.txt`) | 0 matches |
| Credential files | `.env`, `credentials.json`, `*.pem`, `service*account*.json`, tracked now or ever | 0 |
| Personal Gmail addresses | tracked tree | 0 files |
| Licensed data | tracked files named after I/B/E/S, Compustat or CRSP | 7: code, tests, the two CIK-to-PERMNO link tables (identifiers, allowed by ADR-0003) and one file of aggregate comparison statistics; no licensed rows |
| Docs match code | stage shape and stale text: [structure-20261210.md](structure-20261210.md) (M5-08.2, in #298) | see that record |

## B. Build and tests

**Images.** `make run` in the clean clone built the 6 sample-profile images (`versions`, `extract`, `resolve`, `predict`, `api`,
`frontend`) and started the stack: exit 0 in 1.5 minutes. The local Docker layer cache was warm, so this is not a build from scratch.
CI on the same commit built every image on fresh runners: [run 48499845288](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/actions/runs/48499845288), success.

| Where | Image |
|---|---|
| local (`gate_20261210/images_local.txt`) | `claimledger-{api,extract,resolve,predict,frontend,versions}:dev` |
| GKE ([deploy run 48499845440](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/actions/runs/48499845440)) | `claimledger/api-code:71d94c78215e`, `claimledger/frontend:71d94c78215e` |
| Cloud Run (revision `claimledger-api-00025-hox`) | `claimledger/api:2b449cefcf65` (the image of the weekly refresh) |

**Tests.** Every stage's suite in its own fresh locked environment (the commands of `ci.yml`), then the frontend and ruff:

| Stage | Passed | Skipped | Line coverage | Gate |
|---|---|---|---|---|
| api | 389 | 0 | 96.7% | 70% |
| audit | 39 | 0 | 88% | |
| eval | 325 | 1 | 88.7% | 70% |
| explain | 30 | 0 | 58% | |
| extract | 84 | 1 | 71% | |
| ingest | 100 | 0 | 64% | |
| predict | 288 | 0 | 84.4% | 70% |
| process | 199 | 14 | 62% | |
| resolve | 615 | 0 | 87.6% | 70% |
| selection | 21 | 0 | 97.1% | 70% |
| vertex | 5 | 0 | 95% | |
| scripts | 175 | 1 | 60% | |
| **total** | **2,270** | **17** | | |

- Every skip needs data that is not in git:
  - eval (1): the trading lab's full cache, which holds licensed CRSP rows;
  - extract (1): a local copy of a `proc_20261002_r2` seed file;
  - process (14): the local raw cache, a finished processed run, or two run directories for the append-only check;
  - scripts (1): a local `proc_20261123_r1/manifest.json`.
- Frontend: `npm ci`, `npm run lint` (ESLint, 0 warnings allowed) clean, `npm test` 54 passed, `npm run build` ok.
- `ruff check .`: all checks passed.
- Python here was 3.14.7 (uv's default on this Mac); CI pins 3.13. Summary: `gate_20261210/tests.txt`; script: `gate_20261210/run_tests.sh`.

## C. Cold run

**Local stack** (the clean clone, `make run`):
- `/health` OK; `python3 scripts/smoke_cloudrun.py http://localhost:9000` (what `make smoke` runs): 19 checks, 0 failed. Frontend `/` and `/api/health` through its proxy: 200.
- `make system-test` (HTTP and a Playwright browser): 10 passed.
- Logs: no traceback, exception or nginx `[emerg]` line.
- Restart:
  - `make down`, then `make run`: the same smoke answers, system test 10 passed, logs clean.
  - `docker compose restart frontend`: system test 10 passed.
  - `docker compose restart api frontend`: **the frontend exited in 6 of 7 tries** (`gate_20261210/restart_frontend_emerg.txt`) with `[emerg] host not found in upstream "api"`.
    nginx resolves `api` when it starts, and the api container is not yet resolvable at that moment. The frontend service has no
    restart policy in `docker-compose.yml`, so it stays down. Not fixed here (code freeze; frontend owners' choice). Two possible fixes:
    `restart: on-failure` on the frontend service, or a `resolver` with a variable upstream in `nginx.conf.template`.

**Deployed services** (read-only):

| Check | GKE `https://8-233-109-244.sslip.io` | Cloud Run `claimledger-api-y4o5dixf6a-uc.a.run.app` |
|---|---|---|
| `scripts/smoke_cloudrun.py` | 17 checks, 0 failed | 17 checks, 0 failed |
| Demo path (`gate_20261210/demo_path.py`): companies, AAPL ledger and claims, a `not_fulfilled` claim (source `xbrl`), open claims with a probability, its explanation, calibration, ladder | 0 failed | 0 failed |
| Browser: `/`, `/ladder`, `/calibration`, `/live` load with their headings | 0 console errors | not checked (API only) |
| Served versions (`/v1/version`) | code `71d94c78` | code `2b449cef` |

Both services serve the same bundle (`api_bundle_v1@68a06d5b1dcc`), labels `labels_20261209_r1` and model
`m3-04-v0:m503_ci_20261209_48371207259`.

## D. Users

- The GKE footer shows "Not investment advice. A miss is not an accusation of bad faith." and the code, data and model versions
  (`gate_20261210/footer_live.txt`); the local system test checks the same footer.
- **The README's "Known gaps (as of 2026-12-03)" is out of date**: it names Cloud Run revision `claimledger-api-00021-zif` (now
  `00025-hox`) and the GKE app is not in it. M5-08.1 (due 12-12) rewrites it; M5-08.6 updates STATUS.

## Not released, not run

1. A joint restart of `api` and `frontend` on the local stack leaves the frontend down (C above).
2. The README's known gaps are out of date (M5-08.1).
3. #298 (M5-08.2 and M5-05.4) and #297 (licence and the TabPFN attribution) are not in this commit.
4. Not run: `kubectl` checks of the GKE pods (no `gke-gcloud-auth-plugin` on this Mac). The GKE image tags come from the deploy run
   and `/v1/version`.
5. Not run: a cold run on a second machine. The CI `system` job runs the stack and the browser test on a fresh runner for every PR.

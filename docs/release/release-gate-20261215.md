# Release gate, 2026-12-15 (M5-08.3, rerun on the final commit)

This is the gate of `skills/4-service-and-deploy.md` 4.4, rerun by juyuanjuyuan (agent session) on a fresh `git clone` of `main` at
`791694fb`, the merge of #333 on 2026-12-15. That commit's tree is `de195702`, and the clones were taken from #333's head `fc5ef9a6`,
which has the same tree. Since `f537daf8`, the commit deployed on GKE, nothing has changed under `src/`, `deploy/`, `docs/api/`,
`docker-compose.yml`, `Makefile` or `.github/` (#333 is docs only). The scripts are those of the first run,
[`gate_20261210/`](gate_20261210/), unchanged. Outputs are in [`gate_20261215/`](gate_20261215/). Machine: the owner's Mac, Docker 29.7.2.

**Verdict: released for everything that ran.** Every check of A to D that ran passed on this commit. Following M5-08.3, the checks
that did not run are "not released"; they are listed with their reasons at the end. Both failures of the first run are resolved:
- The joint restart of `api` and `frontend` (failed in [release-gate-20261210.md](release-gate-20261210.md)). Fixed on 2026-12-11: `restart: on-failure` (C below).
- The README's known issues. Rewritten "as of 2026-12-10" in M5-08.1, with the GKE teardown line added on 2026-12-14 (D below).

## A. Source

| Check | How | Result |
|---|---|---|
| API contract | `info.version` of `docs/api/openapi.yaml`, `CONTRACT_VERSION` in `src/api/main.py`, `/v1/version` of both services | 1.6.0 in the spec, the code and GKE. Cloud Run answers 1.5.0: it is the fallback, redeployed only by the weekly refresh (README "Known issues"; `gate_20261215/versions_live.txt`) |
| Keys and tokens | the 8 patterns of [secrets-scan-20261209.md](secrets-scan-20261209.md), whole history and tree (`gate_20261215/scan.txt`) | 0 matches |
| Credential files | `.env`, `credentials.json`, `*.pem`, `service*account*.json`, tracked now or ever | 0 |
| Personal Gmail addresses | tracked tree | 0 files |
| Licensed data | tracked files named after I/B/E/S, Compustat or CRSP | the same 7 files as on 2026-12-10: code, a test, the two CIK-to-PERMNO link tables (identifiers, allowed by ADR-0003) and one file of aggregate comparison statistics. No licensed rows |
| Docs match code | stage shape: [structure-20261210.md](structure-20261210.md) (M5-08.2). Code unchanged since `f537daf8`, which CI checked in full | see B |

## B. Build and tests

**Images.** `make run` in the clean clone built the 6 sample-profile images: `versions`, `extract`, `resolve`, `predict`, `api` and
`frontend` (`gate_20261215/images_local.txt`, with image ids). The Docker layer cache was warm. CI built every image on fresh runners on
`f537daf8`, which has the same code: [run 49512367565](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/actions/runs/49512367565),
every job green. CI on `791694fb` ([run 49595926178](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/actions/runs/49595926178), success)
skipped the heavy jobs because that commit changes Markdown only.

| Where | Image |
|---|---|
| local | `claimledger-{api,extract,resolve,predict,frontend,versions}:dev` |
| GKE ([deploy run 49512367553](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/actions/runs/49512367553)) | `claimledger/api-code:f537daf85242`, `claimledger/frontend:f537daf85242` (the commit in `/v1/version` and the footer) |
| Cloud Run | `claimledger/api` of the weekly refresh, code `2b449cef` |

**Tests.** Every stage's suite ran in its own fresh locked environment with the commands of `ci.yml` (`gate_20261210/run_tests.sh`,
unchanged). This time `UV_PYTHON=3.13`, the version CI pins: Python 3.13.15. The first run used 3.14.7. The frontend and ruff ran
after the suites.

| Stage | Passed | Skipped | Line coverage | Gate |
|---|---|---|---|---|
| api | 402 | 0 | 96.8% | 70% |
| audit | 39 | 0 | 88% | |
| eval | 330 | 1 | 88.8% | 70% |
| explain | 33 | 0 | 66% | |
| extract | 84 | 1 | 71% | |
| ingest | 100 | 0 | 64% | |
| predict | 288 | 0 | 84.4% | 70% |
| process | 199 | 14 | 62% | |
| resolve | 616 | 0 | 87.6% | 70% |
| selection | 21 | 0 | 97.1% | 70% |
| vertex | 5 | 0 | 95% | |
| scripts | 187 | 1 | 61% | |
| **total** | **2,304** | **17** | | |

- Every skip needs data that is not in git. The reasons are the same as on 2026-12-10:
  - eval (1): the trading lab's full cache, which holds licensed CRSP rows;
  - extract (1): a local copy of a `proc_20261002_r2` seed file;
  - process (14): the local raw cache, a finished processed run, or two run directories for the append-only check;
  - scripts (1): a local `proc_20261123_r1/manifest.json`.
- Frontend: `npm ci`, `npm run lint` (ESLint, 0 warnings allowed) clean; `npm test` 65 passed; `npm run build` ok.
- `ruff check .`: all checks passed.
- Summary: `gate_20261215/tests.txt`.

## C. Cold run

**Local stack** (the clean clone, `make run`):
- `make run`: exit 0 in 1 minute 2 seconds. The 6 sample-profile images were built and started (`gate_20261215/images_local.txt`). The
  Docker layer cache was warm, so this was not a build from scratch.
- `/health` OK. `python3 scripts/smoke_cloudrun.py http://localhost:9000`: 19 checks, 0 failed (`smoke_local_1.txt`). Through the
  frontend's proxy, `/` and `/api/health` both answered 200.
- `make system-test` (HTTP and a Playwright browser): 11 passed (`system_test_1.txt`).
- Logs after the first start: no traceback, exception or nginx `[emerg]` line.
- Restart:
  - `make down`, then `make run`: smoke 19 checks, 0 failed (`smoke_local_2.txt`); system test 11 passed.
  - `docker compose restart frontend`: system test 11 passed (`restart_1.txt`).
  - `docker compose restart api frontend`, ten tries: the frontend answered `/api/health` 200 within 2 seconds every time
    (`restart_joint.txt`), and the system test afterwards passed 11.
  - In one of the ten tries, nginx started before `api` resolved and logged `[emerg] host not found in upstream "api"`
    (`restart_joint_emerg.txt`). Docker started it again (`restart: on-failure`, restart count 1), so it was serving within the same
    2 seconds. This is the failure of 2026-12-10, now recovered automatically.

**Deployed services** (read-only):

| Check | GKE `https://8-233-109-244.sslip.io` | Cloud Run `claimledger-api-y4o5dixf6a-uc.a.run.app` |
|---|---|---|
| `scripts/smoke_cloudrun.py` | 17 checks, 0 failed | 17 checks, 0 failed |
| Demo path (`gate_20261210/demo_path.py`): companies (350), AAPL ledger and claims, a `not_fulfilled` claim (source `xbrl`), open claims with a probability, its explanation, calibration, ladder | 9 passed, 0 failed | 9 passed, 0 failed |
| Browser (`gate_20261210/footer_live.py`): `/`, `/ladder`, `/calibration`, `/live` load with their headings | 0 console errors | not checked (API only) |
| Served versions (`/v1/version`) | code `f537daf8`, contract 1.6.0, model `m3-04-v0:m503_ci_20261209_48371207259` | code `2b449cef`, contract 1.5.0, model `m3-04-v0:m503_ci_20261210_48596530670` |

GKE was deployed on merge by deploy run [49512367553](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/actions/runs/49512367553) (success).
It serves bundle `api_bundle_v1@68a06d5b1dcc`, labels `labels_20261209_r1` and explanations `f4c6ee36` (`explain_20261211_r1`).

On 2026-12-10 the two services served the same model. They no longer do: Cloud Run now serves the model of a later pipeline run
(`m503_ci_20261210_48596530670`). Both pages show which model they serve. This difference is recorded here, not changed.

## D. Users

- The GKE footer shows "Not investment advice. A miss is not an accusation of bad faith.", the TabPFN attribution, and the code, data and
  model versions (`gate_20261215/footer_live.txt`). The local system test checks the same footer.
- The README's "Known issues and limitations (as of 2026-12-10)" names no stale revision. It covers the sample-only local stack, the base
  rate at the claim date, small samples, coverage by year, no human-audited accuracy, the Cloud Run fallback, TabPFN, and the GKE
  teardown after the grades.

## Not run, so not released

1. `kubectl` checks of the GKE pods: `gcloud` needs a new sign-in on this Mac. The GKE code version comes from the deploy run and
   `/v1/version`.
2. A cold run on a second machine. The CI `system` job runs the stack and the browser test on a fresh runner (run 49512367565 on
   `f537daf8`, every job green).
3. The video file (M5-07.3) is not in the repository and is not part of this gate.

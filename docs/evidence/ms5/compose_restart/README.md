# Local stack: joint restart of api and frontend (release gate item C), 2026-12-11

The first release gate (`docs/release/release-gate-20261210.md`, item C) found that `docker compose restart api frontend` left the
frontend down in 6 of 7 tries: nginx resolves its upstream `api` once, at start (`proxy_pass ${API_UPSTREAM}/`,
`API_UPSTREAM=http://api:9000`), and exits with `[emerg] host not found in upstream "api"` when the api container does not resolve
yet; the compose service had no restart policy (`depends_on` applies to `up` only).

Fix: `restart: on-failure` on the `frontend` service in `docker-compose.yml`. Docker starts nginx again after the failed start, once
`api` resolves. Kept by `tests/scripts/test_compose_restart.py`. The image and `nginx.conf.template` did not change, so the frontend
that GKE serves is the same (Kubernetes restarts that container itself).

Host: juyuanjuyuan's Mac, macOS 26.6.2, Docker 29.7.2, Docker Compose v5.5.1; the sample stack started by `make run`.

| File | What |
|---|---|
| `restart_loop.sh` | `restart_loop.sh [N] [WAIT]`: N joint restarts; per try the frontend's state, its restart count from the policy, the nginx `[emerg]` lines logged and the last status of `GET /api/health` on the frontend within WAIT seconds |
| `before_b71d7639.txt` | `main` `b71d7639`, unchanged compose file, 15 tries: **7 left the frontend `exited`**, no answer for 30 s (each followed by a try that started it again, so the rate is lower than for a stack that is up every time) |
| `after_on_failure.txt` | this branch, 20 tries: **0 left the frontend down**; in 16 nginx failed once and the policy started it again (`policy_restarts=1`, 2 `[emerg]` lines), and `/api/health` answered 200 within about 2 s every time |
| `after_checks.txt` | after 5 more joint restarts on the fix: `/health` and `/` 200; `scripts/smoke_cloudrun.py` through the proxy and direct, 19 requests each, 0 failed; `make system-test` 10 passed; no traceback or exception in the api and frontend logs |

Not run: the CI `system` job does not restart the stack, so CI does not exercise a restart; the gate's rerun (M5-08.3) repeats its own
restart check.

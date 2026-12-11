#!/usr/bin/env bash
# Release gate item C (docs/release/release-gate-20261210.md): restart api and frontend of the local stack together, N times, and
# record whether the frontend serves again through its /api proxy within WAIT seconds.
# Usage, with the stack up (`make run`), from the repo root:  docs/evidence/ms5/compose_restart/restart_loop.sh [N] [WAIT]
# Per try: frontend container state, restarts made by its restart policy during the try (Docker's RestartCount, which a manual
# `docker compose restart` sets back to 0), nginx [emerg] lines logged during the try (2 per failed start), and the last HTTP status of
# GET /api/health on the frontend (000: no answer within WAIT seconds).  Local only: no cloud call.
set -u
N="${1:-10}"
WAIT="${2:-30}"
WEB="${WEB:-http://localhost:3000}"
cid() { docker compose ps -a -q frontend; }
for i in $(seq 1 "$N"); do
  since="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  docker compose restart api frontend >/dev/null 2>&1
  code=000
  for _ in $(seq 1 "$WAIT"); do
    code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 2 "$WEB/api/health" || true)"
    [ "$code" = 200 ] && break
    sleep 1
  done
  c="$(cid)"
  state="$(docker inspect -f '{{.State.Status}}' "$c")"
  restarts="$(docker inspect -f '{{.RestartCount}}' "$c")"
  emerg="$(docker compose logs --no-color --since "$since" frontend 2>/dev/null | grep -c 'emerg' || true)"
  echo "$(date +%H:%M:%S) try $i: frontend=$state policy_restarts=$restarts emerg_lines=$emerg /api/health=$code"
done
